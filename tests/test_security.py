import json, os, sys, tempfile, unittest
sys.path.insert(0, os.path.join(os.path.dirname(__file__),"..","scripts"))
import validate_package as v, transparency as t, advisories as a, scan_package as sc
class T(unittest.TestCase):
    def test_skeleton_confusable(self):
        self.assertTrue(v.cross_package_checks({"my-pkg":"","my_pkg":""}))
        self.assertTrue(v.cross_package_checks({"cli":"","c1i":""}))
    def test_typosquat_warning_not_reject(self):
        v.WARNINGS.clear(); self.assertEqual(v.cross_package_checks({"json":"","jso":""}),[])
        self.assertTrue(any("typosquat" in w for w in v.WARNINGS))
    def test_reserved(self): self.assertTrue(v.cross_package_checks({"spore":""}))
    def test_damerau_transposition(self): self.assertEqual(v.damerau("form","from"),1)
    def test_revoked_key_rejected_unless_yanked(self):
        e={"x":'[[versions]]\nversion="1.0.0"\npublic_key="ed25519:aa"\nyanked=false\n'}
        self.assertTrue(v.revocation_errors(e,{"ed25519:aa":{"revoked_at":"2026-01-01","reason":"compromised"}}))
        e["x"]=e["x"].replace("false","true")
        self.assertEqual(v.revocation_errors(e,{"ed25519:aa":{}}),[])
    def test_transparency_chain(self):
        lines,head=t.chain(t.entries()); self.assertEqual(len(lines),len(t.entries()))
        self.assertEqual(t.verify(),0)
        lines[0]["sha256"]="0"*64
        self.assertNotEqual(t.chain([dict(e) for e in t.entries()])[1],"0"*64)
    def test_advisory_range(self):
        self.assertTrue(a.in_range("1.2.0",">=1.0.0,<1.3.0"))
        self.assertFalse(a.in_range("1.3.0",">=1.0.0,<1.3.0"))
    def test_scan(self):
        with tempfile.TemporaryDirectory() as d:
            open(os.path.join(d,"a.xp"),"w").write('os_exec("rm")\n')
            self.assertTrue(any(f[1]=="shell-exec" for f in sc.scan(d)))
if __name__=="__main__": unittest.main()
