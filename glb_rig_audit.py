"""Read-only GLB 2.0 rig metadata inspection. No external resources are fetched."""
import argparse
import json
import re
import struct
import sys
from pathlib import Path

JSON_TYPE = 0x4E4F534A
BIN_TYPE = 0x004E4942

class GlbError(ValueError):
    """Container or metadata cannot be interpreted as GLB 2.0."""

def read_glb(path):
    path = Path(path)
    with path.open("rb") as source:
        header = source.read(12)
        if len(header) != 12:
            raise GlbError("truncated header")
        magic, version, length = struct.unpack("<4sII", header)
        if magic != b"glTF" or version != 2:
            raise GlbError("expected a GLB 2.0 container")
        if length != path.stat().st_size:
            raise GlbError("declared container length does not match file size")
        offset = 12
        document = None
        bin_chunks = 0
        while offset < length:
            chunk_header = source.read(8)
            if len(chunk_header) != 8:
                raise GlbError("truncated chunk header")
            chunk_len, chunk_type = struct.unpack("<II", chunk_header)
            offset += 8
            if chunk_len % 4 or chunk_len > length - offset:
                raise GlbError("invalid chunk length or alignment")
            if document is None and chunk_type != JSON_TYPE:
                raise GlbError("JSON must be the first chunk")
            if chunk_type == JSON_TYPE:
                if document is not None:
                    raise GlbError("duplicate JSON chunk")
                raw = source.read(chunk_len)
                if len(raw) != chunk_len:
                    raise GlbError("truncated JSON chunk")
                try:
                    document = json.loads(raw.decode("utf-8"))
                except (UnicodeError, ValueError) as exc:
                    raise GlbError("invalid JSON chunk") from exc
                if not isinstance(document, dict):
                    raise GlbError("JSON root must be an object")
            else:
                if chunk_type == BIN_TYPE:
                    bin_chunks += 1
                    if bin_chunks > 1:
                        raise GlbError("duplicate BIN chunk")
                source.seek(chunk_len, 1)
            offset += chunk_len
        if document is None:
            raise GlbError("missing JSON chunk")
        asset = document.get("asset")
        if not isinstance(asset, dict) or not str(asset.get("version", "")).startswith("2."):
            raise GlbError("expected glTF 2.x asset metadata")
        return document, length

def array(document, name):
    value = document.get(name, [])
    if not isinstance(value, list):
        raise GlbError(name + " must be an array")
    if any(not isinstance(x, dict) for x in value):
        raise GlbError(name + " entries must be objects")
    return value

def valid_index(value, count):
    return type(value) is int and 0 <= value < count

def inspect(path, include_names=False):
    document, file_bytes = read_glb(path)
    nodes = array(document, "nodes")
    skins = array(document, "skins")
    meshes = array(document, "meshes")
    animations = array(document, "animations")
    images = array(document, "images")
    buffers = array(document, "buffers")
    warnings = []
    joint_ids = set()
    joints_per_skin = []
    for index, skin in enumerate(skins):
        ids = skin.get("joints")
        if not isinstance(ids, list) or not ids:
            warnings.append("skin %d has no valid joint list" % index)
            ids = []
        good = [j for j in ids if valid_index(j, len(nodes))]
        if len(good) != len(ids):
            warnings.append("skin %d contains an invalid joint reference" % index)
        if len(set(good)) != len(good):
            warnings.append("skin %d contains duplicate joints" % index)
        joints_per_skin.append(len(set(good)))
        joint_ids.update(good)
    skinned_nodes = 0
    for index, node in enumerate(nodes):
        if "skin" in node:
            if not valid_index(node.get("skin"), len(skins)):
                warnings.append("node %d has an invalid skin reference" % index)
            elif not valid_index(node.get("mesh"), len(meshes)):
                warnings.append("node %d has a skin but no valid mesh reference" % index)
            else:
                skinned_nodes += 1
    primitive_count = morph_target_sets = 0
    max_targets = 0
    for index, mesh in enumerate(meshes):
        primitives = mesh.get("primitives", [])
        if not isinstance(primitives, list):
            raise GlbError("mesh primitives must be an array")
        counts=[]
        for primitive in primitives:
            if not isinstance(primitive, dict):
                raise GlbError("mesh primitive must be an object")
            targets = primitive.get("targets", [])
            if not isinstance(targets, list):
                raise GlbError("morph targets must be an array")
            counts.append(len(targets))
            primitive_count += 1
        morph_target_sets += sum(counts)
        max_targets = max([max_targets] + counts)
        if len(set(counts)) > 1:
            warnings.append("mesh %d has inconsistent morph target counts" % index)
    animated_paths = {}
    for animation in animations:
        channels = animation.get("channels", [])
        if not isinstance(channels, list):
            raise GlbError("animation channels must be an array")
        for channel in channels:
            if not isinstance(channel, dict):
                raise GlbError("animation channel must be an object")
            target = channel.get("target", {})
            if not isinstance(target, dict):
                raise GlbError("animation target must be an object")
            name = target.get("path", "unspecified")
            if not isinstance(name, str):
                raise GlbError("animation path must be a string")
            animated_paths[name] = animated_paths.get(name, 0) + 1
            if "node" in target and not valid_index(target["node"], len(nodes)):
                warnings.append("animation channel has an invalid target node")
    def external_count(items):
        return sum(isinstance(item.get("uri"), str) and not item["uri"].startswith("data:") for item in items)
    result = {
        "file": Path(path).name, "format": "GLB 2.0", "file_bytes": file_bytes,
        "nodes": len(nodes), "meshes": len(meshes), "mesh_primitives": primitive_count,
        "skins": len(skins), "skinned_nodes": skinned_nodes,
        "unique_joints": len(joint_ids), "joints_per_skin": joints_per_skin,
        "animations": len(animations), "animation_target_paths": animated_paths,
        "morph_target_sets": morph_target_sets, "max_morph_targets_per_primitive": max_targets,
        "images": len(images), "external_image_references": external_count(images),
        "external_buffer_references": external_count(buffers),
        "cameras": len(array(document, "cameras")), "warnings": warnings,
    }
    if include_names:
        result["joint_names"] = [str(nodes[i].get("name", "node_%d" % i)) for i in sorted(joint_ids)]
        result["finger_named_joint_count"] = sum(bool(re.search(r"thumb|index|middle|ring|pinky|little|finger",n,re.I)) for n in result["joint_names"])
    return result

def main(argv=None):
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("files", nargs="+", type=Path)
    parser.add_argument("--include-names", action="store_true", help="Include joint names; off by default.")
    parser.add_argument("--require-skin", action="store_true", help="Exit nonzero if no usable skin is found.")
    parser.add_argument("--require-animation", action="store_true", help="Exit nonzero if no animation is found.")
    args=parser.parse_args(argv)
    failed=False
    for path in args.files:
        try:
            result=inspect(path, args.include_names)
            if args.require_skin and not result["skinned_nodes"]:
                result["warnings"].append("required usable skin missing");failed=True
            if args.require_animation and not result["animations"]:
                result["warnings"].append("required animation missing");failed=True
            if result["warnings"]:
                failed=True
        except (OSError, GlbError) as exc:
            # Do not expose absolute local paths in diagnostic output.
            msg=exc.strerror if isinstance(exc,OSError) else str(exc)
            result={"file":path.name,"error":msg or type(exc).__name__}
            failed=True
        print(json.dumps(result, ensure_ascii=True, sort_keys=True))
    return int(failed)

if __name__=="__main__":
    sys.exit(main())
