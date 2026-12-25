"""Offline checks of the opt-in notification blueprints (#60).

The blueprints are read as YAML with the Home Assistant ``!input`` tag, and
their conditions are rendered with Jinja2 for every transition between the
states the entities can take. Rule of #9: a transition from or to unknown
never notifies, so no end of restriction or return to green is invented.
"""
import itertools
import unittest
from datetime import datetime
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
        for name in ("vigilance_crues.yaml", "restrictions_usage.yaml", "me_prevenir_lieu.yaml"):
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
        for name in ("vigilance_crues.yaml", "restrictions_usage.yaml", "me_prevenir_lieu.yaml"):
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
        env.globals["now"] = lambda: datetime(2026, 12, 19, 15, 30)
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
                self.assertIn("19/12 à 15:30", text)
                for code in raw_codes:
                    self.assertNotIn(code, text)

    def test_entity_added_without_previous_state_never_notifies(self):
        self.assertFalse(passes(load("restrictions_usage.yaml"), None, "allowed", {}))
        self.assertFalse(passes(load("vigilance_crues.yaml"), None, "red", {"minimum_level": "green"}))

    def test_entity_removed_never_notifies(self):
        self.assertFalse(passes(load("restrictions_usage.yaml"), "prohibited", None, {}))
        self.assertFalse(passes(load("vigilance_crues.yaml"), "red", None, {"minimum_level": "green"}))


# --- « HydroFrance : me prévenir pour ce lieu » (#246, lot C) ---------------

VIGILANCE = ["green", "yellow", "orange", "red"]
PERMISSIONS = ["allowed", "prohibited", "conditional"]
ZONE_LEVELS = ["none", "vigilance", "alerte", "alerte_renforcee", "crise"]
PLACE = "me_prevenir_lieu.yaml"


def place_variables(blueprint, from_state, to_state, inputs=None, attributes=None, env=None):
    """Render the variables as Home Assistant does, inputs falling back to defaults."""
    env = env or jinja2.Environment()
    attributes = attributes or {}
    defaults = {k: v.get("default") for k, v in blueprint["blueprint"]["input"].items()}
    given = {**defaults, **(inputs or {})}

    def state(value):
        return None if value is None else {"state": value, "attributes": attributes, "name": "Lieu x"}

    variables = {"trigger": {"entity_id": "sensor.x", "from_state": state(from_state), "to_state": state(to_state)}}
    for key, value in blueprint["variables"].items():
        if isinstance(value, _Input):
            variables[key] = given[str(value)]
        elif isinstance(value, str):
            variables[key] = env.from_string(value).render(**variables)
        else:
            variables[key] = value
    return variables


def place_passes(from_state, to_state, inputs=None, attributes=None):
    blueprint = load(PLACE)
    variables = place_variables(blueprint, from_state, to_state, inputs, attributes)
    env = jinja2.Environment()
    return all(
        env.from_string(c["value_template"]).render(**variables).strip() == "True"
        for c in blueprint["conditions"]
    )


@unittest.skipIf(jinja2 is None, "jinja2 not installed")
class PlaceBlueprintTests(unittest.TestCase):
    UNKNOWN = ("unknown", "unavailable")

    def test_several_entities_in_one_automation(self):
        selector = load(PLACE)["blueprint"]["input"]["entities"]["selector"]["entity"]
        self.assertTrue(selector["multiple"])
        self.assertEqual(selector["filter"][0]["integration"], "hydrofrance")

    def test_vigilance_same_rules_as_its_own_blueprint(self):
        attributes = {"options": VIGILANCE}
        for old, new in itertools.product([*VIGILANCE, *self.UNKNOWN], repeat=2):
            for minimum in VIGILANCE:
                expected = (old in VIGILANCE and new in VIGILANCE and old != new
                            and max(VIGILANCE.index(old), VIGILANCE.index(new)) >= VIGILANCE.index(minimum))
                with self.subTest(old=old, new=new, minimum=minimum):
                    self.assertEqual(
                        place_passes(old, new, {"minimum_level": minimum}, attributes), expected)

    def test_uses_and_zone_level_only_between_known_states(self):
        for options in (PERMISSIONS, ZONE_LEVELS):
            for old, new in itertools.product([*options, *self.UNKNOWN], repeat=2):
                expected = old in options and new in options and old != new
                with self.subTest(options=options[0], old=old, new=new):
                    self.assertEqual(place_passes(old, new, attributes={"options": options}), expected)
        # An expired order turns unknown, then allowed: no "end of restriction".
        self.assertFalse(place_passes("unknown", "allowed", attributes={"options": PERMISSIONS}))

    def test_numbers_without_threshold_never_notify(self):
        for old, new in (("1.0", "5.0"), ("5.0", "1.0"), ("0.0", "-0.5")):
            with self.subTest(old=old, new=new):
                self.assertFalse(place_passes(old, new, attributes={"unit_of_measurement": "m"}))

    def test_numbers_notify_when_a_threshold_is_crossed_either_way(self):
        unit = {"unit_of_measurement": "m"}
        cases = [
            # (old, new, above, below, expected)
            ("1.9", "2.1", 2, None, True),    # rises above
            ("2.1", "1.9", 2, None, True),    # back below: announced too
            ("2.0", "2.1", 2, None, True),    # from the threshold itself, upwards
            ("2.1", "2.0", 2, None, True),    # back to the threshold
            ("2.1", "2.5", 2, None, False),   # stays above
            ("1.0", "1.5", 2, None, False),   # stays below
            ("0.6", "0.4", None, 0.5, True),  # falls below
            ("0.4", "0.6", None, 0.5, True),  # back above
            ("0.4", "0.3", None, 0.5, False),  # stays below
            ("-1.2", "-0.8", -1, None, True),  # negative heights are fine
            ("unknown", "2.5", 2, None, False),
            ("2.5", "unavailable", 2, None, False),
            ("1.0", "3.0", "", "", False),    # a field left empty in the editor
            ("-0.1", "0.1", 0, None, True),   # a zero threshold is a threshold
            ("0.5", "0.5", 0, 0, False),      # attribute-only change
            ("0.6", "0.5", None, 0.5, False),  # reaches the low threshold, not below it
            ("0.4", "0.5", None, 0.5, True),  # back to the low threshold
            ("1.5", "1.0", 2, 1.2, True),     # both set, only the low one crossed
            ("1.5", "1.7", 2, 1.2, False),    # both set, none crossed
        ]
        for old, new, above, below, expected in cases:
            with self.subTest(old=old, new=new, above=above, below=below):
                self.assertEqual(place_passes(old, new, {"above": above, "below": below}, unit), expected)

    def test_crossing_text(self):
        def crossing(old, new, inputs):
            return place_variables(load(PLACE), old, new, inputs, {"unit_of_measurement": "m"})["crossing"]

        self.assertEqual(crossing("2.1", "2.0", {"above": 2.0}), "revient au seuil de 2,0 m")
        self.assertEqual(crossing("2.1", "1.9", {"above": 2.0}), "repasse en dessous de 2,0 m")
        self.assertEqual(crossing("0.4", "0.5", {"below": 0.5}), "revient au seuil de 0,5 m")
        # One jump through both thresholds names both.
        self.assertEqual(crossing("0.1", "3.0", {"above": 2.0, "below": 0.5}),
                         "passe au-dessus de 2,0 m ; repasse au-dessus de 0,5 m")

    def test_vigilance_recognised_whatever_the_order_of_options(self):
        attributes = {"options": list(reversed(VIGILANCE))}
        self.assertFalse(place_passes("green", "yellow", {"minimum_level": "orange"}, attributes))
        self.assertTrue(place_passes("green", "orange", {"minimum_level": "orange"}, attributes))

    def test_dates_and_texts_never_notify(self):
        # "Last measurement" and other non-numeric states have no options.
        self.assertFalse(place_passes("2026-12-24T10:00:00+00:00", "2026-12-25T10:00:00+00:00",
                                      {"above": 0, "below": 0}))

    def test_entity_added_or_removed_never_notifies(self):
        self.assertFalse(place_passes(None, "red", {"minimum_level": "green"}, {"options": VIGILANCE}))
        self.assertFalse(place_passes("prohibited", None, attributes={"options": PERMISSIONS}))
        self.assertFalse(place_passes(None, "3.0", {"above": 2}, {"unit_of_measurement": "m"}))
        self.assertFalse(place_passes("3.0", None, {"above": 2}, {"unit_of_measurement": "m"}))

    def test_default_notification_renders_in_french(self):
        env = jinja2.Environment()
        env.globals["now"] = lambda: datetime(2026, 12, 19, 15, 30)
        cases = [
            (("green", "orange"), {}, {"options": VIGILANCE, "official_url": "https://example.test/v"},
             ("orange", "vert", "https://example.test/v"), ("green",)),
            (("allowed", "prohibited"), {}, {"options": PERMISSIONS},
             ("interdit", "autorisé", "https://vigieau.gouv.fr"), ("allowed", "prohibited")),
            (("none", "alerte_renforcee"), {}, {"options": ZONE_LEVELS},
             ("alerte renforcée", "aucune restriction"), ("alerte_renforcee",)),
            (("1.9", "2.1"), {"above": 2.0}, {"unit_of_measurement": "m"},
             ("2,1 m", "1,9 m", "passe au-dessus de 2,0 m"), ()),
        ]
        blueprint = load(PLACE)
        (action,) = blueprint["blueprint"]["input"]["notify_action"]["default"]
        self.assertEqual(action["action"], "persistent_notification.create")
        for (old, new), inputs, attributes, expected, raw_codes in cases:
            variables = place_variables(blueprint, old, new, inputs, attributes, env)
            text = " ".join(env.from_string(str(v)).render(**variables) for v in action["data"].values())
            with self.subTest(old=old, new=new):
                self.assertIn("lieu x", text.lower())
                for fragment in expected:
                    self.assertIn(fragment.lower(), text.lower())
                self.assertIn("19/12 à 15:30", text)
                for code in raw_codes:
                    self.assertNotIn(code, text)


try:
    from homeassistant.components.blueprint.models import Blueprint, BlueprintInputs
    from homeassistant.components.blueprint.schemas import BLUEPRINT_SCHEMA
    from homeassistant.util.yaml import load_yaml
except ModuleNotFoundError:  # pragma: no cover - offline unittest run
    Blueprint = None


@unittest.skipIf(Blueprint is None, "Home Assistant not installed")
class HomeAssistantValidationTests(unittest.TestCase):
    def test_entity_alone_is_enough_for_home_assistant(self):
        # Same code path as the automation editor: only the entity is given.
        for name in ("vigilance_crues.yaml", "restrictions_usage.yaml", "me_prevenir_lieu.yaml"):
            blueprint = Blueprint(load_yaml(ROOT / name), expected_domain="automation", schema=BLUEPRINT_SCHEMA)
            key = next(k for k, v in blueprint.inputs.items() if "entity" in v["selector"])
            entity = ["sensor.x"] if blueprint.inputs[key]["selector"]["entity"].get("multiple") else "sensor.x"
            inputs = BlueprintInputs(blueprint, {"use_blueprint": {"path": name, "input": {key: entity}}})
            inputs.validate()
            config = inputs.async_substitute()
            with self.subTest(blueprint=name):
                self.assertEqual(config["triggers"][0]["entity_id"], entity)
                self.assertEqual(config["actions"][0]["action"], "persistent_notification.create")
                self.assertEqual(config["actions"][0]["data"]["notification_id"], "hydrofrance_{{ trigger.entity_id }}")


if __name__ == "__main__":
    unittest.main()
