"""Optional IBM Runtime adapter. Importing this module never submits a quantum job."""

import logging
import time
import math
from qiskit import transpile
from .qaoa import logical_counts, checked_counts

log = logging.getLogger(__name__)


TRANSIENT_ATTEMPTS = 5


def retry(call, check, code, attempts=TRANSIENT_ATTEMPTS, delay=2.0):
    """Retry a provider call on transient (network/service) errors; coded errors pass through."""
    for attempt in range(attempts):
        check()
        try:
            return call()
        except (ValueError, TimeoutError):
            raise
        except Exception:
            if attempt == attempts - 1:
                log.exception("IBM provider call failed after %s attempts", attempts)
                raise ValueError(code) from None
            log.warning("IBM provider call failed (attempt %s/%s); retrying", attempt + 1, attempts, exc_info=True)
            time.sleep(delay * (attempt + 1))


def cancel_safely(job):
    try:
        job.cancel()
    except Exception:
        pass


class IBMRunner:
    def __init__(self, settings, check, seed=None):
        if not settings.enable_qpu or not settings.ibm_quantum_token or not settings.ibm_quantum_backend:
            raise ValueError("QPU_NOT_CONFIGURED")
        from qiskit_ibm_runtime import QiskitRuntimeService, SamplerV2

        check()
        try:
            def connect():
                service = QiskitRuntimeService(
                    channel="ibm_quantum_platform",
                    token=settings.ibm_quantum_token.get_secret_value(),
                    instance=settings.ibm_quantum_instance,
                )
                backend = service.backend(settings.ibm_quantum_backend)
                return backend, backend.status()

            self.backend, status = retry(connect, check, "QPU_BACKEND_UNAVAILABLE")
            if not status.operational or str(status.status_msg).lower() == "internal":
                raise ValueError("QPU_BACKEND_UNAVAILABLE")
            self.maximum_qubits = self.backend.num_qubits
            self.maximum_shots = getattr(self.backend.configuration(), "max_shots", None)
            self.sampler = SamplerV2(mode=self.backend)
            self.device_name = settings.ibm_quantum_backend
            self.seed = seed
            self.max_seconds = getattr(settings, "ibm_quantum_max_seconds", None)
            # Error suppression (no extra shots): dynamical decoupling and Pauli twirling.
            self.error_suppression = None
            try:
                options = self.sampler.options
                options.dynamical_decoupling.enable = True
                options.dynamical_decoupling.sequence_type = "XpXm"
                options.twirling.enable_gates = True
                options.twirling.enable_measure = True
                self.error_suppression = ["dynamical_decoupling:XpXm", "twirling:gates+measure"]
            except AttributeError:
                pass
        except ValueError:
            raise
        except Exception:
            # The user sees one generic message; keep the real provider error in the worker log.
            log.exception("IBM backend connection failed")
            raise ValueError("QPU_BACKEND_UNAVAILABLE") from None
        check()
        self.check = check
        self.job_ids = []
        self.transpile_ms = 0
        self.quantum_seconds = 0.0
        self.job_quantum_seconds = []

    def __call__(self, circuit, shots, seconds):
        self.check()
        start = time.monotonic()
        if circuit.num_qubits > self.maximum_qubits:
            raise ValueError("QPU_BACKEND_CAPACITY")
        if self.maximum_shots is not None and shots > self.maximum_shots:
            raise ValueError("QPU_SHOT_LIMIT")
        if seconds <= 0:
            raise ValueError("COMPUTE_BUDGET_EXCEEDED")
        if self.max_seconds is not None and self.quantum_seconds >= self.max_seconds:
            raise ValueError("QPU_TIME_LIMIT")
        compiled = transpile(circuit, self.backend, optimization_level=3, seed_transpiler=self.seed)
        self.circuit_depth = compiled.depth()
        self.two_qubit_gate_count = sum(
            instruction.operation.num_qubits == 2 for instruction in compiled.data
        )
        self.allocated_qubits = compiled.num_qubits
        self.transpile_ms += (time.monotonic() - start) * 1000
        # Transpilation maps physical qubits but preserves the original classical
        # register. Decode the n measured classical bits, never physical indices.
        measured = next((register for register in compiled.cregs if register.name == "meas"), None)
        if measured is None or measured.size != circuit.num_qubits:
            raise ValueError("QUANTUM_COUNTS_INVALID")
        self.check()
        if time.monotonic() - start >= seconds:
            raise ValueError("COMPUTE_BUDGET_EXCEEDED")
        try:
            job = self.sampler.run([compiled], shots=shots)
        except Exception:
            log.exception("IBM job submission failed")
            raise ValueError("QPU_EXECUTION_FAILED") from None
        try:
            try:
                self.job_ids.append(job.job_id())
            except Exception:
                raise ValueError("QPU_EXECUTION_FAILED") from None
            # Status polls go over the network for minutes; one dropped request must not end the run.
            while not retry(job.in_final_state, self.check, "QPU_EXECUTION_FAILED"):
                self.check()
                if time.monotonic() - start >= seconds:
                    raise TimeoutError("QPU_QUEUE_TIMEOUT")
                time.sleep(min(0.5, max(0.01, seconds - (time.monotonic() - start))))
            self.check()
            remaining = seconds - (time.monotonic() - start)
            if remaining <= 0:
                raise TimeoutError("QPU_QUEUE_TIMEOUT")
            if not retry(job.done, self.check, "QPU_EXECUTION_FAILED"):
                raise ValueError("QPU_EXECUTION_FAILED")
            raw = retry(
                lambda: job.result(timeout=remaining if math.isfinite(remaining) else None)[0].data.meas.get_counts(),
                self.check,
                "QPU_EXECUTION_FAILED",
            )
            if time.monotonic() - start >= seconds:
                raise TimeoutError("QPU_QUEUE_TIMEOUT")
            try:
                used = float(job.usage())
                self.quantum_seconds += used
                self.job_quantum_seconds.append(used)
            except Exception:
                pass  # usage is informational; a missing value must not discard measured counts
            return checked_counts(logical_counts(raw), circuit.num_qubits, shots)
        except BaseException:
            cancel_safely(job)
            raise
