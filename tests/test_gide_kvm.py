"""KVM unit tests. Run: python3 -m unittest discover -s tests -v"""

import os
import sys
import unittest

REPO = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
sys.path.insert(0, REPO)

from gide_core.config import load_config, parse_yaml_subset
from gide_core.mig import parse_create_output, parse_lgip, plan_gpu_policy
from gide_core.vfio import bdf_parts, libvirt_address, normalize_bdf
from hypervisors.kvm.domain import domain_xml, validate
from hypervisors.kvm.network import guest_macs_on_bridge, masquerade_present, vm_mac

ROOT = os.path.join(REPO, "hypervisors", "kvm")

LGIP_SAMPLE = """
+-----------------------------------------------------------------------------+
| GPU instance profiles:                                                      |
|=============================================================================|
|   0  MIG 1g.18gb        19     7/7        17.58      No     16     1     0   |
|   0  MIG 2g.35gb        14     3/3        34.00      No     32     2     0   |
|   0  MIG 7g.141gb        0     1/1       139.00      No    132     7     1   |
+-----------------------------------------------------------------------------+
"""

CREATE_SAMPLE = (
    "Successfully created GPU instance ID  5 on GPU  0 using profile MIG 1g.18gb (ID 19)\n"
    "Successfully created GPU instance ID  6 on GPU  0 using profile MIG 2g.35gb (ID 14)\n"
)


def example_cfg():
    return load_config(os.path.join(ROOT, "config.example.yaml"))


class TestConfig(unittest.TestCase):
    def test_example_parses(self):
        cfg = example_cfg()
        self.assertEqual(len(cfg["gpus"]), 8)
        mig_on = [g for g in cfg["gpus"] if g["mig"]]
        mig_off = [g for g in cfg["gpus"] if not g["mig"]]
        self.assertEqual([g["index"] for g in mig_on], [0, 1, 2, 3])
        self.assertEqual([g["index"] for g in mig_off], [4, 5, 6, 7])
        self.assertGreaterEqual(len(cfg["vms"]), 5)
        self.assertEqual(cfg["network"]["mode"], "nat")
        self.assertEqual(cfg.get("hypervisor"), "kvm")

    def test_subset_empty_list_and_strings(self):
        cfg = parse_yaml_subset("a: []\nb: x\nc:\n  - name: v\n    n: 3\n")
        self.assertEqual(cfg["a"], [])
        self.assertEqual(cfg["b"], "x")
        self.assertEqual(cfg["c"], [{"name": "v", "n": 3}])


class TestBdf(unittest.TestCase):
    def test_normalize_variants(self):
        self.assertEqual(normalize_bdf("00000000:18:00.0"), "0000:18:00.0")
        self.assertEqual(normalize_bdf("18:00.0"), "0000:18:00.0")
        self.assertEqual(normalize_bdf("0000:3b:00.0"), "0000:3b:00.0")

    def test_address_and_parts(self):
        self.assertEqual(bdf_parts("0000:18:00.1"), ("0000", "18", "00", "1"))
        self.assertIn('bus="0x18"', libvirt_address("0000:18:00.0"))

    def test_bad_bdf_rejected(self):
        with self.assertRaises(ValueError):
            normalize_bdf("not-a-bdf")


class TestMigParse(unittest.TestCase):
    def test_lgip(self):
        profiles = parse_lgip(LGIP_SAMPLE)
        self.assertEqual(len(profiles), 3)
        self.assertEqual(profiles[0]["name"], "MIG 1g.18gb")
        self.assertEqual(profiles[0]["id"], 19)

    def test_create_output(self):
        created = parse_create_output(CREATE_SAMPLE)
        self.assertEqual(created[0], (5, "MIG 1g.18gb", 19))
        self.assertEqual(len(created), 2)

    def test_plan_gpu_policy(self):
        lines = plan_gpu_policy({"index": 0, "mig": True, "instances": [{"profile": "1g.18gb", "count": 2}]})
        self.assertTrue(any("-mig 1" in l for l in lines))
        self.assertTrue(any("1g.18gb" in l for l in lines))
        off = plan_gpu_policy({"index": 4, "mig": False})
        self.assertTrue(any("-mig 0" in l for l in off))


class TestDomain(unittest.TestCase):
    def test_mig_vm_xml_valid(self):
        cfg = example_cfg()
        vm = next(v for v in cfg["vms"] if v["gpu_type"] == "mig-vgpu")
        xml = domain_xml(vm, cfg)
        self.assertEqual(validate(xml), [])
        self.assertIn('bus="0x18"', xml)
        self.assertIn('managed="no"', xml)
        self.assertIn('network="default"', xml)

    def test_vfio_vm_uses_pf(self):
        cfg = example_cfg()
        vm = next(v for v in cfg["vms"] if v["gpu_type"] == "vfio-full")
        xml = domain_xml(vm, cfg)
        self.assertIn("vm-vfio-00", xml)
        self.assertEqual(validate(xml), [])

    def test_mac_derivation_stable_and_local(self):
        m1, m2 = vm_mac("vm-x"), vm_mac("vm-x")
        self.assertEqual(m1, m2)
        self.assertTrue(m1.startswith("52:54:00:"))

    def test_explicit_mac_kept(self):
        self.assertEqual(vm_mac("v", "52:54:00:11:22:33"), "52:54:00:11:22:33")


class TestNetwork(unittest.TestCase):
    def test_masquerade_detection(self):
        nat = "Chain POSTROUTING\nMASQUERADE  all  --  192.168.122.0/24  0.0.0.0/0"
        self.assertTrue(masquerade_present(nat))
        self.assertFalse(masquerade_present("Chain POSTROUTING (empty)"))

    def test_bridge_macs(self):
        fdb = "52:54:00:aa:bb:cc dev virbr0 master virbr0\n52:54:00:dd:ee:ff dev vnet0 master virbr0"
        self.assertIn("52:54:00:aa:bb:cc", guest_macs_on_bridge(fdb))


if __name__ == "__main__":
    unittest.main(verbosity=2)
