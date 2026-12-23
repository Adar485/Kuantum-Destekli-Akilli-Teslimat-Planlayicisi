"""Runtime safety uses real Aer locally and fake IBM clients, never real QPU jobs."""

from types import SimpleNamespace
import sys
import pytest
from qiskit import QuantumCircuit
from app.optimization import qaoa, ibm
from app.optimization.qubo import build_qubo
from test_qubo import pool


def test_unlimited_qaoa_crosses_sixty_seconds_and_still_samples(monkeypatch):
    clock = SimpleNamespace(value=0.0)
    def tick():
        clock.value += 61
        return clock.value
    monkeypatch.setattr(qaoa, "time", SimpleNamespace(perf_counter=tick, sleep=lambda _: None))
    result = qaoa.solve_qaoa(
        build_qubo(pool()),
        {"backend": "shots", "seed": 11, "p": 1, "shots": 128, "final_shots": 128, "maxiter": 8},
        1152,
        float("inf"),
    )
    assert clock.value > 60
    assert sum(result["counts"].values()) == 128


def test_unlimited_aer_result_has_no_sdk_timeout():
    class Job:
        def in_final_state(self):
            return True
        def result(self, timeout):
            assert timeout is None
            return "complete"
    assert qaoa.wait_aer(Job(), float("inf"), lambda: None) == "complete"


@pytest.mark.parametrize("backend", ["shots", "noisy"])
def test_sampled_modes_do_not_enumerate_full_qubo_space(monkeypatch, backend):
    def forbidden(*args):
        pytest.fail("Sampled execution must not enumerate all classical states by default")

    monkeypatch.setattr(qaoa, "all_energies", forbidden)
    result = qaoa.solve_qaoa(
        build_qubo(pool()),
        {"backend": backend, "seed": 11, "p": 1, "shots": 128, "final_shots": 256, "maxiter": 8},
        1280,
        20,
    )
    assert result["metrics"]["total_shots"] <= 1280
    assert result["metrics"]["optimality_diagnostics_requested"] is False
    assert result["quantum"]["prob_optimal"] is None
    assert sum(result["counts"].values()) == 256


def test_qpu_uses_only_provider_samples_without_aer_or_exact_search(monkeypatch):
    def forbidden(*args, **kwargs):
        pytest.fail("QPU mode must not instantiate Aer or enumerate all states")

    monkeypatch.setattr(qaoa, "all_energies", forbidden)
    monkeypatch.setattr(qaoa, "AerSimulator", forbidden)
    calls = []

    def provider(circuit, shots, seconds):
        assert seconds > 0 and circuit.num_clbits == 4
        calls.append(shots)
        return {"0101": shots}

    result = qaoa.solve_qaoa(
        build_qubo(pool()),
        {"backend": "qpu", "seed": 11, "p": 1, "shots": 128, "final_shots": 128, "maxiter": 8},
        1152,
        20,
        qpu=provider,
    )
    assert result["bits"] == [0, 1, 0, 1]
    assert result["metrics"]["total_shots"] == sum(calls)
    assert result["quantum"]["prob_optimal"] is None


@pytest.mark.parametrize(
    "counts", [{}, {"0x": 128}, {"0": 128}, {"01": -1}, {"01": 127}, {"01": 128.0}, {"01": True}]
)
def test_invalid_provider_counts_cannot_become_route_results(counts):
    with pytest.raises(ValueError, match="QUANTUM_COUNTS_INVALID"):
        qaoa.checked_counts(counts, 2, 128)


def test_aer_cancellation_is_cooperative_and_keeps_original_exception():
    cancelled = []

    def cancel():
        cancelled.append(True)
        raise RuntimeError("cancel itself failed")

    def check():
        raise RuntimeError("CANCELLED_BY_USER")

    job = SimpleNamespace(in_final_state=lambda: False, cancel=cancel)
    with pytest.raises(RuntimeError, match="CANCELLED_BY_USER"):
        qaoa.wait_aer(job, float("inf"), check)
    assert cancelled == [True]


def fake_ibm(monkeypatch, *, operational=True, status_msg="active", maximum_qubits=2, maximum_shots=256):
    submitted = []
    cancelled = []
    backend = SimpleNamespace(
        num_qubits=maximum_qubits,
        status=lambda: SimpleNamespace(operational=operational, status_msg=status_msg),
        configuration=lambda: SimpleNamespace(max_shots=maximum_shots),
    )
    job = SimpleNamespace(
        in_final_state=lambda: True,
        done=lambda: True,
        job_id=lambda: "mock-job",
        cancel=lambda: cancelled.append(True),
        result=lambda **kw: [
            SimpleNamespace(data=SimpleNamespace(meas=SimpleNamespace(get_counts=lambda: {"10": 128})))
        ],
    )

    def run(circuits, shots):
        submitted.append((circuits, shots))
        return job

    monkeypatch.setitem(
        sys.modules,
        "qiskit_ibm_runtime",
        SimpleNamespace(
            QiskitRuntimeService=lambda **kw: SimpleNamespace(backend=lambda name: backend),
            SamplerV2=lambda **kw: SimpleNamespace(run=run),
        ),
    )
    settings = SimpleNamespace(
        enable_qpu=True,
        ibm_quantum_backend="mock-backend",
        ibm_quantum_instance=None,
        ibm_quantum_token=SimpleNamespace(get_secret_value=lambda: "test-token"),
    )
    monkeypatch.setattr(ibm, "transpile", lambda circuit, *args, **kw: circuit)
    return settings, submitted, cancelled, job


@pytest.mark.parametrize("operational,msg", [(False, "active"), (True, "internal")])
def test_unavailable_ibm_backend_rejected_before_submission(monkeypatch, operational, msg):
    settings, submitted, _, _ = fake_ibm(monkeypatch, operational=operational, status_msg=msg)
    with pytest.raises(ValueError, match="QPU_BACKEND_UNAVAILABLE"):
        ibm.IBMRunner(settings, lambda: None)
    assert not submitted


def test_ibm_shot_qubit_guards_and_classical_bit_mapping(monkeypatch):
    settings, submitted, _, _ = fake_ibm(monkeypatch)
    runner = ibm.IBMRunner(settings, lambda: None)
    too_large = QuantumCircuit(3)
    too_large.measure_all()
    with pytest.raises(ValueError, match="QPU_BACKEND_CAPACITY"):
        runner(too_large, 128, 10)
    circuit = QuantumCircuit(2)
    circuit.measure_all()
    with pytest.raises(ValueError, match="QPU_SHOT_LIMIT"):
        runner(circuit, 512, 10)
    assert not submitted
    # Qiskit classical "10" means logical q0=0,q1=1, independent of physical layout.
    assert runner(circuit, 128, 10) == {"01": 128}
    assert len(submitted) == 1 and runner.job_ids == ["mock-job"]


def test_ibm_does_not_submit_after_transpilation_exhausts_deadline(monkeypatch):
    settings, submitted, _, _ = fake_ibm(monkeypatch)
    clock = SimpleNamespace(value=0.0)
    monkeypatch.setattr(ibm, "time", SimpleNamespace(monotonic=lambda: clock.value))

    def transpile(circuit, *args, **kwargs):
        clock.value = 11
        return circuit

    monkeypatch.setattr(ibm, "transpile", transpile)
    runner = ibm.IBMRunner(settings, lambda: None)
    circuit = QuantumCircuit(2)
    circuit.measure_all()
    with pytest.raises(ValueError, match="COMPUTE_BUDGET_EXCEEDED"):
        runner(circuit, 128, 10)
    assert not submitted


def test_ibm_failed_job_is_not_polled_until_timeout(monkeypatch):
    settings, submitted, cancelled, job = fake_ibm(monkeypatch)
    job.done = lambda: False
    runner = ibm.IBMRunner(settings, lambda: None)
    circuit = QuantumCircuit(2)
    circuit.measure_all()
    with pytest.raises(ValueError, match="QPU_EXECUTION_FAILED"):
        runner(circuit, 128, 10)
    assert len(submitted) == 1 and cancelled == [True]


def test_ibm_submission_failure_uses_safe_error(monkeypatch):
    settings, _, _, _ = fake_ibm(monkeypatch)
    runner = ibm.IBMRunner(settings, lambda: None)

    def fail(*args, **kwargs):
        raise RuntimeError("sensitive-provider-response")

    runner.sampler.run = fail
    circuit = QuantumCircuit(2)
    circuit.measure_all()
    with pytest.raises(ValueError, match="^QPU_EXECUTION_FAILED$"):
        runner(circuit, 128, 10)


def test_ibm_job_id_failure_cancels_submitted_job(monkeypatch):
    settings, submitted, cancelled, job = fake_ibm(monkeypatch)
    runner = ibm.IBMRunner(settings, lambda: None)

    def fail():
        raise RuntimeError("sensitive-provider-response")

    job.job_id = fail
    circuit = QuantumCircuit(2)
    circuit.measure_all()
    with pytest.raises(ValueError, match="^QPU_EXECUTION_FAILED$"):
        runner(circuit, 128, 10)
    assert len(submitted) == 1 and cancelled == [True]


@pytest.mark.parametrize(
    "raw", [{True: 128}, {1: 128}, {"10": True}, {"10": 128.5}, {"1 0": 64, "10": 64}, []]
)
def test_raw_provider_counts_cannot_hide_invalid_types_or_duplicate_register_keys(raw):
    with pytest.raises(ValueError, match="QUANTUM_COUNTS_INVALID"):
        qaoa.checked_counts(qaoa.logical_counts(raw), 2, 128)


def test_hybrid_qpu_optimises_locally_and_submits_only_the_final_sampling():
    calls = []

    def provider(circuit, shots, seconds):
        calls.append(shots)
        return {"0101": shots}

    result = qaoa.solve_qaoa(
        build_qubo(pool()),
        {"backend": "qpu", "optimize_on": "simulator", "seed": 11, "p": 1, "shots": 128, "final_shots": 256, "maxiter": 8},
        1152,
        60,
        qpu=provider,
    )
    assert calls == [256]  # one device job, never one per optimiser step
    assert result["bits"] == [0, 1, 0, 1]
    assert result["quantum"]["backend"] == "qpu" and result["metrics"]["optimizer_backend"] == "statevector"
    assert result["quantum"]["shots_per_eval"] == 0 and result["metrics"]["total_shots"] == 256
    # The ideal simulator probability of the same parameters is kept next to the measured one.
    assert 0 <= result["metrics"]["ideal_prob_optimal"] <= 1
    # Every quantum key is written to quantum_executions as a column (worker.record_quantum_execution).
    from app.database.models import QuantumExecution

    assert set(result["quantum"]) <= set(QuantumExecution.__table__.columns.keys())
    # Measured optimum probability comes from the device counts, not from the simulator.
    assert result["quantum"]["prob_optimal"] in (0.0, 1.0)


def test_default_qpu_mode_still_runs_every_optimiser_step_on_the_device():
    calls = []

    def provider(circuit, shots, seconds):
        calls.append(shots)
        return {"0101": shots}

    result = qaoa.solve_qaoa(
        build_qubo(pool()),
        {"backend": "qpu", "seed": 11, "p": 1, "shots": 128, "final_shots": 128, "maxiter": 8},
        1152,
        20,
        qpu=provider,
    )
    assert len(calls) > 1 and result["metrics"]["optimizer_backend"] == "qpu"


def test_ibm_error_suppression_usage_and_time_limit(monkeypatch):
    settings, submitted, _, job = fake_ibm(monkeypatch)
    settings.ibm_quantum_max_seconds = 5
    job.usage = lambda: 3.0
    options = SimpleNamespace(
        dynamical_decoupling=SimpleNamespace(), twirling=SimpleNamespace()
    )
    monkeypatch.setitem(
        sys.modules,
        "qiskit_ibm_runtime",
        SimpleNamespace(
            QiskitRuntimeService=lambda **kw: SimpleNamespace(
                backend=lambda name: SimpleNamespace(
                    num_qubits=2,
                    status=lambda: SimpleNamespace(operational=True, status_msg="active"),
                    configuration=lambda: SimpleNamespace(max_shots=256),
                )
            ),
            SamplerV2=lambda **kw: SimpleNamespace(run=lambda circuits, shots: job, options=options),
        ),
    )
    runner = ibm.IBMRunner(settings, lambda: None, 11)
    assert options.dynamical_decoupling.enable and options.twirling.enable_gates
    assert runner.error_suppression and runner.device_name == "mock-backend"
    circuit = QuantumCircuit(2)
    circuit.measure_all()
    runner(circuit, 128, 10)
    runner(circuit, 128, 10)
    assert runner.quantum_seconds == 6.0 and runner.job_quantum_seconds == [3.0, 3.0]
    with pytest.raises(ValueError, match="QPU_TIME_LIMIT"):
        runner(circuit, 128, 10)


def test_ibm_status_poll_survives_transient_network_errors(monkeypatch):
    import time as real_time

    settings, submitted, cancelled, job = fake_ibm(monkeypatch)
    monkeypatch.setattr(ibm, "time", SimpleNamespace(monotonic=real_time.monotonic, sleep=lambda _: None))
    failures = iter([ConnectionError("reset"), ConnectionError("reset")])

    def flaky():
        error = next(failures, None)
        if error:
            raise error
        return True

    job.in_final_state = flaky
    runner = ibm.IBMRunner(settings, lambda: None)
    circuit = QuantumCircuit(2)
    circuit.measure_all()
    assert runner(circuit, 128, 60) == {"01": 128}
    assert len(submitted) == 1 and not cancelled


def test_ibm_persistent_poll_failure_gives_coded_error_and_cancels(monkeypatch):
    import time as real_time

    settings, submitted, cancelled, job = fake_ibm(monkeypatch)
    monkeypatch.setattr(ibm, "time", SimpleNamespace(monotonic=real_time.monotonic, sleep=lambda _: None))

    def broken():
        raise ConnectionError("network down")

    job.in_final_state = broken
    runner = ibm.IBMRunner(settings, lambda: None)
    circuit = QuantumCircuit(2)
    circuit.measure_all()
    with pytest.raises(ValueError, match="QPU_EXECUTION_FAILED"):
        runner(circuit, 128, 60)
    assert cancelled
