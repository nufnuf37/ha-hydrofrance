"""Offline checks of the opt-in notification blueprints (#60).

The blueprints are read as YAML with the Home Assistant ``!input`` tag, and
their conditions are rendered with Jinja2 for every transition between the
states the entities can take. Rule of #9: a transition from or to unknown
never notifies, so no end of restriction or return to green is invented.
"""
import itertools
import unittest
from pathlib import Path

import yaml

try:
    import jinja2
except ModuleNotFoundError:  # pragma: no cover
    jinja2 = None

ROOT = Path(__file__).parents[2] / "blueprints" / "automation" / "hydrofrance"


class _Input(str):
    pass


class _Loader(yaml.SafeLoader):
    pass


_Loader.add_constructor("!input", lambda loader, node: _Input(loader.construct_scalar(node)))


def load(name):
    return yaml.load((ROOT / name).read_text(encoding="utf-8"), Loader=_Loader)  # noqa: S506


def passes(blueprint, from_state, to_state, inputs):
    env = jinja2.Environment()
    def state(value):
        return None if value is None else {"state": value, "attributes": {}, "name": "x"}

    trigger = {"from_state": state(from_state), "to_state": state(to_state)}
    variables = {"trigger": trigger}
    for key, value in blueprint["variables"].items():
        if isinstance(value, _Input):
            variables[key] = inputs[str(value)]
        elif isinstance(value, str):
            variables[key] = env.from_string(value).render(**variables)
        else:
            variables[key] = value
    return all(
        env.from_string(c["value_template"]).render(**variables).strip() == "True"
        for c in blueprint["conditions"]
    )


class StructureTests(unittest.TestCase):
    def test_blueprints_are_opt_in_and_never_act_by_themselves(self):
        for name in ("vigilance_crues.yaml", "restrictions_usage.yaml"):
            blueprint = load(name)
            self.assertEqual(blueprint["blueprint"]["domain"], "automation")
            self.assertIsInstance(blueprint["actions"], _Input)
            self.assertEqual(blueprint["triggers"][0]["trigger"], "state")
            selector = next(iter(blueprint["blueprint"]["input"].values()))["selector"]["entity"]
            self.assertEqual(selector["filter"][0]["integration"], "hydrofrance")


@unittest.skipIf(jinja2 is None, "jinja2 not installed")
class TransitionTests(unittest.TestCase):
    UNKNOWN = ("unknown", "unavailable")

    def test_vigilance_only_known_changes_above_the_threshold(self):
        blueprint = load("vigilance_crues.yaml")
        levels = ["green", "yellow", "orange", "red"]
        for old, new in itertools.product([*levels, *self.UNKNOWN], repeat=2):
            for minimum in levels:
                expected = (old in levels and new in levels and old != new
                            and max(levels.index(old), levels.index(new)) >= levels.index(minimum))
                with self.subTest(old=old, new=new, minimum=minimum):
                    self.assertEqual(passes(blueprint, old, new, {"minimum_level": minimum}), expected)

    def test_restrictions_never_announce_an_end_from_unknown(self):
        blueprint = load("restrictions_usage.yaml")
        known = ["allowed", "prohibited", "conditional"]
        for old, new in itertools.product([*known, *self.UNKNOWN], repeat=2):
            expected = old in known and new in known and old != new
            with self.subTest(old=old, new=new):
                self.assertEqual(passes(blueprint, old, new, {}), expected)
        # An expired order turns unknown, then allowed: no "end of restriction".
        self.assertFalse(passes(blueprint, "unknown", "allowed", {}))

    def test_every_optional_input_has_a_default(self):
        # The UI refuses to save an automation with an input left empty and no
        # default ("Missing input notify_action", seen in prod on 19/12/2026).
        # Only the entity to follow must be chosen.
        for name in ("vigilance_crues.yaml", "restrictions_usage.yaml"):
            inputs = load(name)["blueprint"]["input"]
            for key, spec in inputs.items():
                if "entity" in spec["selector"]:
                    continue
                with self.subTest(blueprint=name, input=key):
                    self.assertIn("default", spec)

    def test_default_notification_renders_in_french(self):
        cases = {
            "vigilance_crues.yaml": (("green", "orange"), {"minimum_level": "yellow"},
                                     {"section_name": "Loire tourangelle", "official_url": "https://example.test/v"},
                                     ("Loire tourangelle", "orange", "vert", "https://example.test/v"), ("green",)),
            "restrictions_usage.yaml": (("allowed", "prohibited"), {},
                                        {"theme": "Arroser", "document_url": "https://example.test/a.pdf",
                                         "valid_until": "2027-01-31"},
                                        ("Arroser", "interdit", "autorisé", "2027-01-31", "https://example.test/a.pdf"),
                                        ("allowed", "prohibited")),
        }
        env = jinja2.Environment()
        for name, ((old, new), inputs, attributes, expected, raw_codes) in cases.items():
            blueprint = load(name)
            trigger = {"entity_id": "sensor.x",
                       "from_state": {"state": old, "attributes": attributes, "name": "x"},
                       "to_state": {"state": new, "attributes": attributes, "name": "x"}}
            variables = {"trigger": trigger}
            for key, value in blueprint["variables"].items():
                if isinstance(value, _Input):
                    variables[key] = inputs[str(value)]
                elif isinstance(value, str):
                    variables[key] = env.from_string(value).render(**variables)
                else:
                    variables[key] = value
            (action,) = blueprint["blueprint"]["input"]["notify_action"]["default"]
            self.assertEqual(action["action"], "persistent_notification.create")
            text = " ".join(env.from_string(str(v)).render(**variables) for v in action["data"].values())
            with self.subTest(blueprint=name):
                for fragment in expected:
                    self.assertIn(fragment.lower(), text.lower())
                for code in raw_codes:
                    self.assertNotIn(code, text)

    def test_entity_added_without_previous_state_never_notifies(self):
        self.assertFalse(passes(load("restrictions_usage.yaml"), None, "allowed", {}))
        self.assertFalse(passes(load("vigilance_crues.yaml"), None, "red", {"minimum_level": "green"}))

    def test_entity_removed_never_notifies(self):
        self.assertFalse(passes(load("restrictions_usage.yaml"), "prohibited", None, {}))
        self.assertFalse(passes(load("vigilance_crues.yaml"), "red", None, {"minimum_level": "green"}))


if __name__ == "__main__":
    unittest.main()
