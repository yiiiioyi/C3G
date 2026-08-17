from scripts.audit_c3g_p1_t4_all_fail_mechanism import max_run


def test_max_run():
    assert max_run([]) == 0
    assert max_run([False, True, True, False, True]) == 2
    assert max_run([True, True, True]) == 3
