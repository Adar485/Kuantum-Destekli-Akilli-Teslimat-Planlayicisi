"""Optional IBM Runtime adapter. Importing this module never submits a quantum job."""

import time
from qiskit import transpile
from .qaoa import logical_counts


class IBMRunner:
    def __init__(self, settings, check):
        if not settings.enable_qpu or not settings.ibm_quantum_token or not settings.ibm_quantum_backend:
            raise ValueError("QPU_NOT_CONFIGURED")
        from qiskit_ibm_runtime import QiskitRuntimeService, SamplerV2

        service = QiskitRuntimeService(
            channel="ibm_quantum_platform",
            token=settings.ibm_quantum_token.get_secret_value(),
            instance=settings.ibm_quantum_instance,
        )
        self.backend = service.backend(settings.ibm_quantum_backend)
        self.sampler = SamplerV2(mode=self.backend)
        self.check = check
        self.job_ids = []
        self.transpile_ms = 0

    def __call__(self, circuit, shots, seconds):
        self.check()
        start = time.monotonic()
        compiled = transpile(circuit, self.backend, optimization_level=1)
        self.circuit_depth = compiled.depth()
        self.two_qubit_gate_count = sum(
            instruction.operation.num_qubits == 2 for instruction in compiled.data
        )
        self.allocated_qubits = compiled.num_qubits
        self.transpile_ms += (time.monotonic() - start) * 1000
        self.check()
        job = self.sampler.run([compiled], shots=shots)
        self.job_ids.append(job.job_id())
        try:
            while not job.done():
                self.check()
                if time.monotonic() - start >= seconds:
                    raise TimeoutError("QPU_QUEUE_TIMEOUT")
                time.sleep(min(0.5, max(0.01, seconds - (time.monotonic() - start))))
            return logical_counts(
                job.result(timeout=max(0.1, seconds - (time.monotonic() - start)))[0].data.meas.get_counts()
            )
        except BaseException:
            job.cancel()
            raise
