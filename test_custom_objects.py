import json
from pathlib import Path
import tempfile
import unittest
from unittest import mock

import custom_objects as custom
import studio_agent as studio
import verify

BOX = {"shape": "box", "position": [0, 0.5, 0], "size": [1, 1, 1], "color": "#112233"}
HOUSE = """```
walls: box 3 2 2.4 #a33b2e
roof: wedge 3.4 1 2.8 #4a4a50 on walls
front door: box 0.9 1.3 0.1 #f0e6d0 front walls low
knob: sphere 0.1 0.1 0.1 #ffffff front door
```"""


def built(reply, taken=()):
    return custom.build(reply, taken)


class PartTests(unittest.TestCase):
    def test_bad_parts_are_refused(self):
        changes = [{"shape": "car"}, {"shape": None}, {"shape": []}, {"position": [0, 0]}, {"position": [0, 0, 11]},
                   {"position": [0, 0, True]}, {"position": "0,0,0"}, {"size": [1, 1, 0]}, {"size": [1, -1, 1]},
                   {"size": [1, 1, float("nan")]}, {"size": [1, 1, 21]}, {"rotation": [0, 0, 361]}, {"color": "red"},
                   {"color": 7}, {"name": ""}, {"name": "a\nb"}, {"name": "x" * 33}, {"name": 3},
                   {"script": "res://x.gd"}, {"path": "C:/x"}]
        for change in changes:
            with self.subTest(change=change), self.assertRaises(ValueError):
                custom.parts([{**BOX, **change}])
        for value in (None, {}, [], [None], [BOX] * 33, [{"shape": "box"}]):
            with self.subTest(value=str(value)[:40]), self.assertRaises(ValueError):
                custom.parts(value)

    def test_bounds_follow_godot_rotation_order(self):
        # studio_test.gd checks the same part against Godot's own transform.
        low, high = custom.bounds([{"position": [1, 2, 3], "size": [1, 2, 4], "rotation": [30, 40, 50]}])
        for got, expected in zip(low + high, [-0.8629, 0.1116, 0.8747, 2.8629, 3.8884, 5.1253]):
            self.assertAlmostEqual(got, expected, 3)


class BuildTests(unittest.TestCase):
    def test_object_stands_centered_on_the_ground(self):
        result = built({"name": "tall box!", "parts": [{**BOX, "position": [5, -4, 3], "size": [1, 2, 1]}]}, {"tall_box"})
        self.assertEqual((result["id"], result["kind"]), ("tall_box_2", "custom"))
        self.assertEqual(result["parts"][0]["position"], [0, 1, 0])

    def test_units_are_brought_to_a_usable_size(self):
        for size in ([400, 200, 100], [0.04, 0.02, 0.01]):
            low, high = custom.bounds(built({"name": "x", "parts": [{**BOX, "position": [0, 0, 0], "size": size}]})["parts"])
            self.assertAlmostEqual(high[0] - low[0], 3, 1)
            self.assertAlmostEqual(low[1], 0, 2)

    def test_largest_color_is_the_main_color(self):
        result = built({"name": "x", "parts": [BOX, {**BOX, "size": [2, 2, 2], "color": "#ABCDEF"}]})
        self.assertEqual(result["color"], "#abcdef")
        self.assertNotIn("color", result["parts"][1])
        self.assertEqual(result["parts"][0]["color"], "#112233")

    def test_names_become_valid_ids(self):
        for name in ("", "123", "../../x", "  a  b ", "é" * 50, "x" * 500):
            with self.subTest(name=name[:10]):
                studio.scene([built({"name": name, "parts": [BOX]}, {"Object"})])
        for reply in ({"name": 4, "parts": [BOX]}, {"parts": [BOX]}, {"name": "x", "parts": [BOX], "code": ""}):
            with self.assertRaises(ValueError):
                built(reply)


class LayoutTests(unittest.TestCase):
    def test_house_parts_touch(self):
        walls, roof, door, knob = custom.layout(HOUSE)
        self.assertEqual(walls["position"], [0, 1, 0])
        self.assertEqual(roof["position"], [0, 2.5, 0])
        self.assertAlmostEqual(door["position"][1], 0.65)
        self.assertAlmostEqual(door["position"][2], 1.25)
        # "door" finds "front door", and the knob sits on its outside.
        self.assertAlmostEqual(knob["position"][2], 1.35)

    def test_copies(self):
        parts = custom.layout("body: box 2 1 4 #111111\nwheels: cylinder 0.8 0.2 0.8 #222222 wheels body\n"
                              "mirrors: box 0.1 0.1 0.1 #333333 sides body high\nlegs: box 0.2 1 0.2 #444444 legs body")
        self.assertEqual([p["name"] for p in parts][1:7],
                         ["wheels 1", "wheels 2", "wheels 3", "wheels 4", "mirrors 1", "mirrors 2"])
        self.assertEqual({(p["position"][0], p["rotation"][2]) for p in parts[1:5]}, {(-1, 90), (1, 90)})
        self.assertEqual({p["position"][0] for p in parts[7:]}, {-0.9, 0.9})
        self.assertEqual(max(custom.bounds(parts[7:])[1][1], 0), 0)

    def test_repeated_and_unusable_replies(self):
        self.assertEqual(len(custom.layout(HOUSE + "\n" + HOUSE * 20)), 4)
        self.assertEqual(len(custom.layout("\n".join(f"part {i}: box 1 1 {i}.5 #111111 on" for i in range(90)))), 32)
        for reply in ("", "I'm sorry, but I can't assist with that request.", "sword: box 1 1 1 #112233",
                      '{"name":"x"}', "a: box 1 1 #112233\nb: car 1 1 1 #112233"):
            with self.subTest(reply=reply), self.assertRaisesRegex(ValueError, "usable parts"):
                custom.layout(reply)
        # Impossible sizes are caught by the same checks as every other reply.
        with self.assertRaises(ValueError):
            built({"name": "x", "parts": custom.layout("a: box 1 0 1 #112233\nb: box 1 1 1 #112233")})

    def test_title(self):
        for task, expected in (("Make a house with a red roof", "house"), ("please build me an old boat.", "old_boat"),
                               ("dragon", "dragon"), ("Create", "Object")):
            self.assertEqual(built({"name": custom.title(task), "parts": [BOX]})["id"], expected)


class StudioCustomTests(unittest.TestCase):
    used = {"model": "small", "prompt_tokens": 9, "completion_tokens": 5}

    def setUp(self):
        self.items = studio.scene([dict(id="Oak", kind="tree", position=[0, 0, 1], color="#118855"),
                                   {**built({"name": "cart", "parts": custom.layout(HOUSE)})}])
        self.data = dict(objects=self.items, selected="cart", mode="edit", task="Change it", part=1)

    def paste(self, reply, **change):
        data = {**self.data, **change}
        prompt = studio.handle({**data, "action": "copy"})["prompt"]
        key = prompt.split('"revision":"')[-1].split('"')[0]
        return prompt, studio.handle({**data, "action": "paste", "reply": json.dumps({**reply, "revision": key})})["objects"]

    def test_local_model_builds_and_keeps_the_scene(self):
        with mock.patch("code_lab.infer", return_value=(HOUSE, {"prompt_tokens": 9})) as ask:
            result = studio.handle({**self.data, "action": "ask", "mode": "build", "task": "Make a hut"})["objects"]
        self.assertEqual(result[:2], self.items)
        self.assertEqual((result[2]["id"], len(result[2]["parts"])), ("hut", 4))
        self.assertLess(len(ask.call_args.args[0].encode()), 12000 - 800 * 4)

    def test_unusable_local_reply_gets_one_simpler_try(self):
        ask = dict(self.data, action="ask", mode="build", task="Make a hut with a red roof")
        with mock.patch("code_lab.infer", side_effect=[("Sorry", self.used), (HOUSE, self.used)]) as infer:
            result = studio.handle(ask)
        self.assertEqual(result["objects"][-1]["id"], "hut")
        self.assertEqual(result["usage"]["completion_tokens"], 10)
        first, second = [call.args[0] for call in infer.call_args_list]
        self.assertIn("object: a hut with a red roof\n", first)
        self.assertIn("object: hut\n", second)
        with mock.patch("code_lab.infer", return_value=("Sorry", self.used)) as infer:
            with self.assertRaisesRegex(ValueError, "usable parts"):
                studio.handle(ask)
        self.assertEqual(infer.call_count, 2)

    def test_agent_builds_from_exact_parts(self):
        prompt, result = self.paste({"name": "cart", "parts": [BOX]}, mode="build")
        self.assertIn("rotation", prompt)
        self.assertEqual(result[-1]["id"], "cart_2")

    def test_only_the_selected_part_changes(self):
        _, result = self.paste({"part": 1, "size": [4, 2, 3], "color": "#ff0000"})
        before, after = self.items[1]["parts"], result[1]["parts"]
        self.assertEqual((after[1]["size"], after[1]["color"], after[1]["shape"]), ([4, 2, 3], "#ff0000", "wedge"))
        self.assertEqual((after[0], after[2:], result[0]), (before[0], before[2:], self.items[0]))
        for reply in ({"part": 0, "size": [1, 1, 1]}, {"part": 1}, {"size": [1, 1, 1]}, {"part": 1, "id": "Oak"},
                      {"part": True, "size": [1, 1, 1]}, {"part": 1, "size": [0, 1, 1]}):
            with self.subTest(reply=reply), self.assertRaises(ValueError):
                self.paste(reply)
        for part in (4, -2, "1", 1.0, True):
            with self.subTest(part=part), self.assertRaises(ValueError):
                self.paste({"part": part, "size": [1, 1, 1]}, part=part)

    def test_reply_for_another_part_is_stale(self):
        prompt = studio.handle({**self.data, "action": "copy"})["prompt"]
        key = prompt.split('"revision":"')[-1].split('"')[0]
        with self.assertRaisesRegex(ValueError, "Stale"):
            studio.handle({**self.data, "action": "paste", "part": 0,
                           "reply": json.dumps({"part": 0, "color": "#ff0000", "revision": key})})

    def test_whole_object(self):
        prompt, result = self.paste({"id": "cart", "parts": [BOX, BOX]}, part=-1)
        self.assertIn("complete new list", prompt)
        self.assertEqual(len(result[1]["parts"]), 2)
        self.assertNotIn("complete new list", studio.instruction(self.items, "cart", "edit", "x", local=True))
        with self.assertRaises(ValueError):
            self.paste({"id": "Oak", "parts": [BOX]}, part=-1, selected="Oak")

    def test_ready_made_shapes_have_no_parts_and_unknown_ones_get_advice(self):
        with self.assertRaises(ValueError):
            studio.scene([{**self.items[0], "parts": [BOX]}])
        with self.assertRaises(ValueError):
            studio.scene([{**self.items[0], "kind": "custom"}])
        for kind in ("sword", None, []):
            with self.subTest(kind=kind), self.assertRaisesRegex(ValueError, "Build an object"):
                studio.scene([{**self.items[0], "kind": kind}])

    def test_largest_draft_can_be_exported_and_reopened(self):
        part = {"name": "n" * 32, "shape": "cylinder", "position": [-9.123] * 3, "size": [19.123] * 3,
                "rotation": [-359.123] * 3, "color": "#abcdef"}
        items = [dict(id="o" * 30 + str(i + 10), kind="custom", position=[-19.123456789012345] * 3, color="#abcdef",
                      scale=1.1234567890123457, yaw=-359.12345678901234, parts=[part] * 5) for i in range(40)]
        items += [dict(id="p" * 30 + str(i + 10), kind="lighthouse", position=[-19.123456789012345] * 3,
                       color="#abcdef", scale=1.1234567890123457, yaw=-359.12345678901234) for i in range(8)]
        with tempfile.TemporaryDirectory() as tmp, mock.patch.object(verify, "RESULTS", Path(tmp).resolve()):
            name = studio.handle({**self.data, "action": "export", "objects": items})["saved"]
            raw = (verify.RESULTS / name).read_text()
        self.assertEqual(studio.handle(dict(action="open", reply=raw))["objects"], items)
        items[0]["parts"] = [part] * 6
        with self.assertRaisesRegex(ValueError, "200 parts"):
            studio.scene(items)
