"""Build and verify fixed low-health STS2 skins from the local originals."""
from pathlib import Path
import json
import re
import struct
import sys

sys.dont_write_bytecode = True
ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT.parent / "STS2SkinMerger"))
from pck_utils import read_pck_index, read_pck_bytes, write_pck_v3

SOURCE = ROOT / "original"
RELEASE = ROOT / "output" / "v1.0.0"
PROFILES = [
    ("ironclad", "18ironcladHpWear107111", "ironcladHpWear107111"),
    ("defect", "18defect107111", "defect"),
]
SCENES = {
    "character_select": "cs_stage2",
    "characters": "stage4",
    "merchant": "shop_stage4",
    "rest_site": "rest_stage4",
}
RESOURCE_REF = re.compile(r'res://([^"\r\n]+)')
IMPORT_TARGET = re.compile(r'^path="res://([^"]+)"$', re.M)


def single(mapping, predicate):
    keys = [key for key in mapping if predicate(key)]
    if len(keys) != 1:
        raise ValueError(f"Expected one matching resource, found {keys}")
    return keys[0]


def build(character, folder, mod_id):
    original = SOURCE / folder
    pack = original / f"{mod_id}.pck"
    index = read_pck_index(str(pack))
    get = lambda key: read_pck_bytes(str(pack), *index[key])
    files = {}
    tests = []
    for scene, stage in SCENES.items():
        scene_prefix = f"animations/{scene}/{character}/"
        target = single(index, lambda key: key.startswith(scene_prefix) and key.endswith("_skel_data.tres"))
        resource = re.sub(r' uid="uid://[^"]+"', "", get(target).decode())
        refs = RESOURCE_REF.findall(resource)
        atlas = single(refs, lambda key: key.endswith(".atlas"))
        skeleton = single(refs, lambda key: key.endswith(".skel"))
        atlas_import, skeleton_import = atlas + ".import", skeleton + ".import"
        imported_atlas = IMPORT_TARGET.search(get(atlas_import).decode())[1]
        imported_skeleton = IMPORT_TARGET.search(get(skeleton_import).decode())[1]
        atlas_document = json.loads(get(imported_atlas))
        page = atlas_document["atlas_data"].lstrip().splitlines()[0]
        if not page.lower().endswith(".png") or "/" in page:
            raise ValueError(f"Unexpected texture page {page}")
        texture_import = str(Path(atlas).parent / (page + ".import")).replace("\\", "/")
        imported_texture = IMPORT_TARGET.search(get(texture_import).decode())[1]

        stage_base = f"battlewear/{character}/{stage}"
        stage_atlas = get(stage_base + ".atlas").decode()
        old_page = stage_atlas.splitlines()[0]
        if old_page != stage + ".ctex":
            raise ValueError(f"Unexpected atlas header {old_page}")
        remapped_atlas = page + stage_atlas[len(old_page):]
        texture = get(stage_base + ".ctex")
        if texture[:4] != b"GST2":
            raise ValueError(f"Invalid texture header in {stage_base}")
        dims = struct.unpack_from("<II", texture, 8)
        atlas_size = re.search(r"^\s*size:\s*(\d+),\s*(\d+)", stage_atlas, re.M)
        if dims != tuple(map(int, atlas_size.groups())):
            raise ValueError(f"Atlas and texture dimensions differ in {stage_base}")

        # The MechaNeko stages use the room's original skeleton. Ironclad ships a distinct
        # skeleton per stage, including a matching character selection skeleton.
        original_skeleton = get(imported_skeleton)
        stage_skeleton_path = stage_base + ".skel"
        stage_skeleton = get(stage_skeleton_path) if stage_skeleton_path in index else original_skeleton

        atlas_document["atlas_data"] = remapped_atlas
        additions = {
            target: resource.encode(),
            atlas: remapped_atlas.encode(),
            atlas_import: get(atlas_import),
            imported_atlas: json.dumps(atlas_document, ensure_ascii=False, separators=(",", ":")).encode(),
            skeleton: stage_skeleton,
            skeleton_import: get(skeleton_import),
            imported_skeleton: stage_skeleton,
            texture_import: get(texture_import),
            imported_texture: texture,
        }
        for key, data in additions.items():
            if key in files and files[key] != data:
                raise ValueError(f"Conflicting packed resource {key}")
            files[key] = data
        tests.append({"scene": scene, "resource": target, "width": dims[0], "height": dims[1],
                      "atlas_regions": imported_atlas, "texture": imported_texture, "stage": stage})

    # Keep the existing selection IDs so SkinChanger can resolve the user's current choices.
    manifest = json.loads((original / "mod_manifest.json").read_text(encoding="utf-8-sig"))
    name = "战士" if character == "ironclad" else "机器人 MechaNeko"
    manifest.update(name=f"{name} · 固定残血外观", description="固定使用旧版最低血量档外观。纯资源包。",
                    version="1.0.30" if character == "ironclad" else "0.7.44",
                    has_dll=False, has_pck=True, dependencies=[], affects_gameplay=False)
    target = RELEASE / folder
    target.mkdir(parents=True, exist_ok=True)
    packed = target / pack.name
    write_pck_v3(str(packed), files)
    (target / "mod_manifest.json").write_text(json.dumps(manifest, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    packed_index = read_pck_index(str(packed))
    assert set(packed_index) == set(files)
    for path, expected in files.items():
        assert read_pck_bytes(str(packed), *packed_index[path]) == expected, path
    assert not any(key.endswith((".dll", ".gd", ".gdc")) or key.startswith("battlewear/") for key in packed_index)
    print(f"{mod_id}: {len(files)} files, {packed.stat().st_size:,} bytes")
    return {"pack": str(packed), "tests": tests}


if __name__ == "__main__":
    report = [build(*profile) for profile in PROFILES]
    (RELEASE / "resource-checks.json").write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
