import inspect

from c3g.experiments import f6_r2_execution


def test_shared_runner_has_opt_in_fresh_base_and_adapter_factory():
    signature = inspect.signature(f6_r2_execution._run_branch)
    assert signature.parameters["force_execute_base"].default is False
    assert signature.parameters["adapter_factory"].default is None
