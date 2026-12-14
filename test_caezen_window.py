"""Finding the app's own window: by process, not by title alone (an Explorer window can share the title)."""
from caezen_window import find_own_window

MINE = 4242


def test_picks_our_pid_window_even_when_another_pid_has_the_same_title():
    windows = lambda: [(1, 999, True, "Caezen"), (2, MINE, True, "Caezen")]
    assert find_own_window("Caezen", pid=MINE, windows=windows) == 2


def test_ignores_windows_of_other_pids():
    windows = lambda: [(1, 999, True, "Caezen"), (3, 1000, True, "Caezen")]
    assert find_own_window("Caezen", pid=MINE, windows=windows) is None


def test_ignores_hidden_windows_and_other_titles_of_ours():
    windows = lambda: [(1, MINE, False, "Caezen"), (2, MINE, True, "Other")]
    assert find_own_window("Caezen", pid=MINE, windows=windows) is None


def test_not_found_is_none_and_a_failing_enumeration_is_too():
    assert find_own_window("Caezen", pid=MINE, windows=lambda: []) is None

    def boom():
        raise OSError("no")
    assert find_own_window("Caezen", pid=MINE, windows=boom) is None


def test_defaults_to_this_process_and_a_real_enumeration_does_not_crash():
    assert find_own_window("No such Caezen window 4f1c") is None
