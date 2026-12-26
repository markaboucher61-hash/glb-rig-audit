import contextlib
import io
import json
from pathlib import Path
import struct
import tempfile
import unittest
import glb_rig_audit as audit

def build(doc, binary=b""):
    metadata=json.dumps(doc).encode()
    metadata+=b" " * ((-len(metadata))%4)
    chunks=struct.pack("<II",len(metadata),audit.JSON_TYPE)+metadata
    if binary:
        binary+=b"\0"*((-len(binary))%4)
        chunks+=struct.pack("<II",len(binary),audit.BIN_TYPE)+binary
    return struct.pack("<4sII",b"glTF",2,12+len(chunks))+chunks

class TestAudit(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory()
        self.path=Path(self.temp.name)/"fixture.glb"
        self.doc={"asset":{"version":"2.0"},"nodes":[{"name":"Root"},{"name":"IndexFinger"},{"mesh":0,"skin":0}],"skins":[{"joints":[0,1]}],"meshes":[{"primitives":[{"targets":[{},{}]}]}],"animations":[{"channels":[{"target":{"node":1,"path":"rotation"}}]}],"images":[{"uri":"texture.png"}],"buffers":[{"uri":"geometry.bin"}]}
    def tearDown(self):
        self.temp.cleanup()
    def write(self):
        self.path.write_bytes(build(self.doc,b"fixture"))
    def test_rig(self):
        self.write();r=audit.inspect(self.path)
        self.assertEqual((r["unique_joints"],r["skinned_nodes"],r["morph_target_sets"]),(2,1,2))
        self.assertEqual(r["animation_target_paths"],{"rotation":1})
        self.assertEqual(r["external_image_references"],1)
        self.assertEqual(r["external_buffer_references"],1)
        self.assertEqual(r["warnings"],[])
    def test_names_opt_in(self):
        self.write();self.assertNotIn("joint_names",audit.inspect(self.path))
        self.assertEqual(audit.inspect(self.path,True)["finger_named_joint_count"],1)
    def test_no_external_reads(self):
        self.write();self.assertEqual(audit.inspect(self.path)["external_image_references"],1)
    def test_bad_header(self):
        self.path.write_bytes(b"bad")
        with self.assertRaises(audit.GlbError):audit.inspect(self.path)
    def test_wrong_length(self):
        self.path.write_bytes(build(self.doc)[:-1])
        with self.assertRaises(audit.GlbError):audit.inspect(self.path)
    def test_joint_reference(self):
        self.doc["skins"][0]["joints"]=[0,99];self.write()
        self.assertTrue(audit.inspect(self.path)["warnings"])
    def test_morph_inconsistent(self):
        self.doc["meshes"][0]["primitives"].append({"targets":[]});self.write()
        self.assertTrue(audit.inspect(self.path)["warnings"])
    def test_require_skin(self):
        self.doc["skins"]=[];self.doc["nodes"]=[];self.write()
        with contextlib.redirect_stdout(io.StringIO()) as o:
            self.assertEqual(audit.main([str(self.path),"--require-skin"]),1)
        self.assertIn("required usable skin missing",json.loads(o.getvalue())["warnings"])
    def test_default_omits_path(self):
        self.write()
        with contextlib.redirect_stdout(io.StringIO()) as o:
            self.assertEqual(audit.main([str(self.path)]),0)
        self.assertEqual(json.loads(o.getvalue())["file"],"fixture.glb")
        self.assertNotIn(str(self.path.parent),o.getvalue())

if __name__=="__main__": unittest.main()
