"""Optional IBM Runtime adapter. Importing this module never submits a quantum job."""

import time
import math
from qiskit import transpile
from .qaoa import logical_counts, checked_counts


def cancel_safely(job):
    try:
        job.cancel()
    except Exception:
        pass


class IBMRunner:
    def __init__(self, settings, check):
        if not settings.enable_qpu or not settings.ibm_quantum_token or not settings.ibm_quantum_backend:
            raise ValueError("QPU_NOT_CONFIGURED")
        from qiskit_ibm_runtime import QiskitRuntimeService, SamplerV2

        check()
        try:
            service = QiskitRuntimeService(
                channel="ibm_quantum_platform",
                token=settings.ibm_quantum_token.get_secret_value(),
                instance=settings.ibm_quantum_instance,
            )
            self.backend = service.backend(settings.ibm_quantum_backend)
            status = self.backend.status()
            if not status.operational or str(status.status_msg).lower() == "internal":
                raise ValueError("QPU_BACKEND_UNAVAILABLE")
            self.maximum_qubits = self.backend.num_qubits
            self.maximum_shots = getattr(self.backend.configuration(), "max_shots", None)
            self.sampler = SamplerV2(mode=self.backend)
        except Exception:
            raise ValueError("QPU_BACKEND_UNAVAILABLE") from None
        check()
        self.check = check
        self.job_ids = []
        self.transpile_ms = 0

    def __call__(self, circuit, shots, seconds):
        self.check()
        start = time.monotonic()
        if circuit.num_qubits > self.maximum_qubits:
            raise ValueError("QPU_BACKEND_CAPACITY")
        if self.maximum_shots is not None and shots > self.maximum_shots:
            raise ValueError("QPU_SHOT_LIMIT")
        if seconds <= 0:
            raise ValueError("COMPUTE_BUDGET_EXCEEDED")
        compiled = transpile(circuit, self.backend, optimization_level=1)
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
            raise ValueError("QPU_EXECUTION_FAILED") from None
        try:
            try:
                self.job_ids.append(job.job_id())
            except Exception:
                raise ValueError("QPU_EXECUTION_FAILED") from None
            while not job.in_final_state():
                self.check()
                if time.monotonic() - start >= seconds:
                    raise TimeoutError("QPU_QUEUE_TIMEOUT")
                time.sleep(min(0.5, max(0.01, seconds - (time.monotonic() - start))))
            self.check()
            remaining = seconds - (time.monotonic() - start)
            if remaining <= 0:
                raise TimeoutError("QPU_QUEUE_TIMEOUT")
            if not job.done():
                raise ValueError("QPU_EXECUTION_FAILED")
            try:
                raw = job.result(timeout=remaining if math.isfinite(remaining) else None)[0].data.meas.get_counts()
            except Exception:
                raise ValueError("QPU_EXECUTION_FAILED") from None
            if time.monotonic() - start >= seconds:
                raise TimeoutError("QPU_QUEUE_TIMEOUT")
            return checked_counts(logical_counts(raw), circuit.num_qubits, shots)
        except BaseException:
            cancel_safely(job)
            raise
