"""Tests for TaskPlanner compound-command segmentation.

MOCKED: no registry side effects; uses a trivial registry stub so step
resolution falls through to legacy_routing predictably.
"""
import unittest

from src.cognition.planner.planner import TaskPlanner


class _Registry:
    def __init__(self, names=None):
        self._names = list(names or [])

    def list_capabilities(self):
        return list(self._names)


def _cmds(steps):
    return [s["params"]["cmd"] for s in steps]


class PlannerSplitTests(unittest.TestCase):
    def setUp(self):
        # Empty registry => everything resolves to legacy_routing, so we can
        # assert on the segmentation itself.
        self.planner = TaskPlanner(registry=_Registry([]))

    def test_empty_goal_returns_no_steps(self):
        self.assertEqual(self.planner.plan("   "), [])

    def test_single_command_is_one_step(self):
        steps = self.planner.plan("open notepad")
        self.assertEqual(len(steps), 1)
        self.assertEqual(steps[0]["capability"], "legacy_routing")
        self.assertEqual(steps[0]["params"]["cmd"], "open notepad")

    def test_then_splits_into_two_steps(self):
        steps = self.planner.plan("open notepad then play music")
        self.assertEqual(_cmds(steps), ["open notepad", "play music"])

    def test_and_then_and_after_that_split(self):
        steps = self.planner.plan("open chrome and then search for python after that take a note")
        self.assertEqual(_cmds(steps), ["open chrome", "search for python", "take a note"])

    def test_bare_and_splits_only_when_tail_is_a_command(self):
        # Tail "play music" starts with an action verb -> split.
        steps = self.planner.plan("open notepad and play music")
        self.assertEqual(_cmds(steps), ["open notepad", "play music"])

    def test_bare_and_preserved_inside_single_command(self):
        # "cats and dogs" is content, not a second command -> stays one step.
        steps = self.planner.plan("search for cats and dogs")
        self.assertEqual(len(steps), 1)
        self.assertEqual(steps[0]["params"]["cmd"], "search for cats and dogs")

    def test_mixed_explicit_and_bare_conjunction(self):
        steps = self.planner.plan("open notepad and play music then what time is it")
        self.assertEqual(_cmds(steps), ["open notepad", "play music", "what time is it"])

    def test_registry_match_binds_capability_directly(self):
        planner = TaskPlanner(registry=_Registry(["tell_time"]))
        steps = planner.plan("tell time")
        self.assertEqual(steps[0]["capability"], "tell_time")

    def test_content_with_and_not_oversplit_when_tail_non_verb(self):
        steps = self.planner.plan("translate hello and goodbye")
        self.assertEqual(len(steps), 1)


if __name__ == "__main__":
    unittest.main()
