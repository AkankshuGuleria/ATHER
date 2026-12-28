"""Check and tidy one object made of simple stretched parts. Parts are data, never code."""
import itertools
import math
import re

SHAPES = ("box", "sphere", "cylinder", "cone", "wedge")
FIELDS = {"name", "shape", "position", "size", "rotation", "color"}
PARTS = 32
SCENE_PARTS = 200
REACH = 10
COLOR = "#[0-9a-fA-F]{6}"


def triple(value, low, high, name):
    if (not isinstance(value, list) or len(value) != 3
            or not all(type(v) in (int, float) and math.isfinite(v) and low <= v <= high for v in value)):
        raise ValueError(f"Each part needs a {name} of three numbers from {low} to {high}.")
    return [round(v, 3) for v in value]


def part(value, reach=REACH, least=0.01):
    """A part without a color uses the main color of its object."""
    if not isinstance(value, dict) or set(value) - FIELDS or not {"shape", "position", "size"} <= set(value):
        raise ValueError("A part has only a name, shape, position, size, rotation and color.")
    if value["shape"] not in SHAPES:
        raise ValueError("Build parts from " + ", ".join(SHAPES) + ".")
    result = {"shape": value["shape"],
              "position": triple(value["position"], -reach, reach, "position"),
              "size": triple(value["size"], least, 2 * reach, "size"),
              "rotation": triple(value.get("rotation", [0, 0, 0]), -360, 360, "rotation")}
    if "name" in value:
        if not isinstance(value["name"], str) or not re.fullmatch("[A-Za-z0-9][A-Za-z0-9 _-]{0,31}", value["name"]):
            raise ValueError("Name parts with up to 32 plain letters, digits or spaces.")
        result["name"] = value["name"]
    if "color" in value:
        if not isinstance(value["color"], str) or not re.fullmatch(COLOR, value["color"]):
            raise ValueError("Use six-digit hex colors such as #e56843 for parts.")
        result["color"] = value["color"].lower()
    return result


def parts(value, reach=REACH, least=0.01):
    if not isinstance(value, list) or not 1 <= len(value) <= PARTS:
        raise ValueError(f"A custom object needs 1 to {PARTS} parts.")
    return [part(item, reach, least) for item in value]


def bounds(items):
    """Return the lowest and highest corner, using Godot's rotation order (Y, then X, then Z)."""
    low, high = [math.inf] * 3, [-math.inf] * 3
    for item in items:
        (sx, cx), (sy, cy), (sz, cz) = [(math.sin(math.radians(a)), math.cos(math.radians(a)))
                                        for a in item["rotation"]]
        rows = ((cy * cz + sy * sx * sz, sy * sx * cz - cy * sz, sy * cx),
                (cx * sz, cx * cz, -sx),
                (cy * sx * sz - sy * cz, sy * sz + cy * sx * cz, cy * cx))
        for i, row in enumerate(rows):
            half = sum(abs(a) * s / 2 for a, s in zip(row, item["size"]))
            low[i] = min(low[i], item["position"][i] - half)
            high[i] = max(high[i], item["position"][i] + half)
    return low, high


def build(reply, taken):
    """Turn a model's reply into a named object that stands on the ground at a usable size."""
    if set(reply) != {"name", "parts"}:
        raise ValueError("Expected a JSON object with a name and a parts array.")
    # Models mix up units, so accept a wide range here and bring the whole object to scale.
    items = parts(reply["parts"], 1000, 0.001)
    low, high = bounds(items)
    extent = max(b - a for a, b in zip(low, high))
    factor = 1 if 0.5 <= extent <= 6 else 3 / extent
    base = [(low[0] + high[0]) / 2, low[1], (low[2] + high[2]) / 2]
    for item in items:
        item["position"] = [round((p - b) * factor, 3) for p, b in zip(item["position"], base)]
        item["size"] = [max(0.01, round(s * factor, 3)) for s in item["size"]]
    # The color covering the most volume becomes the main color. Its parts follow later recolors.
    weight = {}
    for item in items:
        color = item.setdefault("color", "#b8b8b8")
        weight[color] = weight.get(color, 0) + math.prod(item["size"])
    main = max(weight, key=weight.get)
    for item in items:
        if item["color"] == main:
            del item["color"]
    if not isinstance(reply["name"], str):
        raise ValueError("Give the object a short name.")
    stem = re.sub("[^A-Za-z0-9]+", "_", reply["name"][:80]).strip("_0123456789")[:26].strip("_") or "Object"
    name = next(n for n in itertools.chain([stem], (f"{stem}_{i}" for i in itertools.count(2))) if n not in taken)
    return {"id": name, "kind": "custom", "position": [0, 0, 0], "color": main, "scale": 1, "yaw": 0,
            "parts": parts(items)}


# A basic model knows that a roof goes on the walls, but not at which coordinates. It writes one
# line per part and names a neighbor. This file calculates where the part goes.
NUMBER = r"(\d*\.?\d+)"
LINE = re.compile(r"^\W*([A-Za-z][\w ]*?)\W*:\s*(" + "|".join(SHAPES) + r")\s+" + r"[\sx,]+".join([NUMBER] * 3) +
                  r"\s+(" + COLOR + r")\b[ ]*([a-z]*)[ ]*([^\n]*)$", re.M)
EDGES = {"left": (0, -1), "right": (0, 1), "front": (2, 1), "back": (2, -1)}


def spots(shape, size, word, words, parent):
    """Return the size and every center for a part placed against its neighbor."""
    if parent is None:
        return size, [[0, size[1] / 2, 0]], [0, 0, 0]
    at, whole = parent["position"], parent["size"]
    width, height, depth = size
    # Round shapes touch in one point only, so let them overlap slightly.
    sink = 0.12 * min(height, whole[1]) if parent["shape"] == "sphere" or shape == "sphere" else 0
    above = at[1] + (whole[1] + height) / 2 - sink
    below = at[1] - (whole[1] + height) / 2 + sink
    level = at[1] + (whole[1] - height) / 2 * (("high" in words) - ("low" in words))
    corners = [(a, b) for a in (-1, 1) for b in (1, -1)]
    if word == "wheels":
        across = max(width, depth)
        return [across, min(height, across / 2), across], [
            [at[0] + a * whole[0] / 2, at[1] - whole[1] / 2, at[2] + b * (whole[2] / 2 - across * 0.7)]
            for a, b in corners], [0, 0, 90]
    if word == "legs":
        return size, [[at[0] + a * (whole[0] - width) / 2, below, at[2] + b * (whole[2] - depth) / 2]
                      for a, b in corners], [0, 0, 0]
    if word == "sides":
        return size, [[at[0] + a * (whole[0] + width) / 2, level, at[2]] for a in (-1, 1)], [0, 0, 0]
    center = [at[0], below if word == "under" else above, at[2]]
    if word in EDGES:
        axis, sign = EDGES[word]
        center[1] = level
        center[axis] += sign * (whole[axis] + size[axis]) / 2
    else:
        for axis, sign in (EDGES[w] for w in words if w in EDGES):
            center[axis] += sign * (whole[axis] - size[axis]) / 2
    return size, [center], [0, 0, 0]


def neighbor(words, names):
    """Find the part named at the start of these words. Return it and the remaining words."""
    for cut in range(len(words), 0, -1):
        wanted = " ".join(words[:cut])
        for name in names:
            if name == wanted or name.endswith(" " + wanted):
                return names[name], words[cut:]
    return None, words


def layout(reply):
    result, names, seen = [], {}, set()
    for match in LINE.finditer(reply):
        name, shape, color, word = match[1].lower()[:28].strip(), match[2], match[6], match[7]
        size = [float(match[i]) for i in (3, 4, 5)]
        # A small model sometimes repeats itself until it runs out of room.
        if (name, shape, *size) in seen:
            continue
        seen.add((name, shape, *size))
        parent, words = neighbor(match[8].lower().split(), names)
        if parent is None and result:
            parent = result[-1]
        size, centers, rotation = spots(shape, size, word, words, parent)
        for i, center in enumerate(centers, 1):
            item = {"name": f"{name} {i}" if len(centers) > 1 else name, "shape": shape, "position": center,
                    "size": size, "rotation": rotation, "color": color}
            result.append(item)
        names[name] = result[-1]
    if len(result) < 2:
        raise ValueError("The model did not describe usable parts. Try a simpler object, or a larger model.")
    return result[:PARTS]


def subject(task):
    """Basic models follow the samples best when the request is a plain noun, like the samples."""
    verb = r"^\W*(please\s+)?(make|build|create|design|draw|add|generate)\b(\s+me\b)?\s*"
    return re.sub(verb, "", task.strip(), flags=re.I)


def title(task):
    """Name the object after the request, such as house for "Make a house with a red roof"."""
    words = re.split(r"\b(?:with|that|which|on|in|for)\b|[.,;:]", subject(task), maxsplit=1, flags=re.I)[0]
    return re.sub(r"^\W*(a|an|the|one)\b", "", words, flags=re.I).strip()


SAMPLES = """a pickup truck
chassis: box 1.4 0.5 3.2 #d94f30
cab: box 1.3 0.7 1.1 #d94f30 on chassis
windshield: box 1.1 0.4 0.05 #a8d8f0 front cab
headlights: box 0.25 0.15 0.05 #fff2b0 front chassis
wheels: cylinder 0.7 0.25 0.7 #222222 wheels chassis

a hammer
handle: cylinder 0.16 1.6 0.16 #8a5a33
head: box 0.9 0.35 0.35 #70757d on handle
claw: wedge 0.3 0.3 0.3 #70757d left head

a barn
walls: box 3 2 2.4 #a33b2e
roof: wedge 3.4 1 2.8 #4a4a50 on walls
door: box 0.9 1.3 0.08 #f0e6d0 front walls low
windows: box 0.08 0.5 0.6 #a8d8f0 sides walls

a dog
body: box 0.5 0.5 1.2 #a9743f
legs: cylinder 0.15 0.6 0.15 #8a5a33 legs body
head: box 0.45 0.5 0.5 #a9743f front body high
ears: cone 0.12 0.2 0.1 #8a5a33 on head
nose: sphere 0.15 0.12 0.15 #222222 front head
tail: cone 0.1 0.5 0.1 #a9743f back body high

a street lamp
base: cylinder 0.5 0.2 0.5 #333a40
pole: cylinder 0.12 2.6 0.12 #333a40 on base
bulb: sphere 0.4 0.4 0.4 #fff2b0 on pole
cap: cone 0.6 0.25 0.6 #333a40 on bulb

a park bench
seat: box 2 0.1 0.6 #b07a45
legs: box 0.1 0.5 0.1 #44484f legs seat
backrest: box 2 0.6 0.08 #b07a45 on seat back
"""


def simple_request(task):
    """For a basic local model."""
    return ("You design 3D objects from simple parts. Write one line per part:\n"
            "part name: shape width height depth color place other part\n\n"
            "Shapes are box, sphere, cylinder, cone and wedge (a roof). Sizes are in meters. The first part has no "
            "place. Places are: on, under, front, back, left, right, sides (a copy on both sides), legs (four copies "
            "under the corners) and wheels (four wheels). Add low or high to align a front, back, left, right or sides "
            "part.\n\n" + SAMPLES + "\nNow write the parts of this object: " + (subject(task) or task) +
            "\nStart with its lowest part and work upward. Use 4 to 8 different parts that this object really has, "
            "never the whole object as one part. Choose fitting sizes and colors. Plain lines only, no JSON.")


def exact_request(task):
    """For a capable agent, which can give exact parts."""
    return ('Build one 3D object from simple parts. Return {"name":"table","parts":[{"name":"top","shape":"box",'
            '"position":[0,1,0],"size":[2,0.1,1],"color":"#8a5a33"},{"name":"leg","shape":"cylinder",'
            '"position":[-0.8,0.48,0],"size":[0.15,0.95,0.15],"color":"#4b3020"}]} with the parts of the requested '
            f'object. Use 2 to {PARTS} parts. Shapes: ' + ", ".join(SHAPES) + '. position is the center of a part in '
            'meters as [x,y,z], y is up and the front faces +z. size is [width,height,depth] before rotation. '
            'Optional "rotation":[x,y,z] in degrees, applied in Godot order (y, then x, then z). A cylinder or cone '
            'stands upright. The ridge of a wedge runs along z. Parts should touch.\nTask: ' + task +
            "\nReturn one JSON object only. No code or explanation.")
