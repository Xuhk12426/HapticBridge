"""Model-free synthetic scope checks; no actual renderer or source decode."""
import unittest
import json
from unittest.mock import patch
import numpy as np
from xcapture_causal_reachability import controlled_evidence,BOUND,metrics,approved_identity,PINS,sha

class Tests(unittest.TestCase):
    def fixture(self):
        e=np.zeros((40,128),dtype=np.float64)
        b=e[:,:126].reshape(-1,18,7)
        # Low and Body coherent strong measured impact; other bands no texture.
        b[4:30,0:2,0:2]=.03
        b[4:30,0:2,2:4]=.02
        b[4:30,0:2,5]=1
        b[4:30,0:2,6]=.02
        # Remove one band in a window: neither band should change there.
        b[13:17,1,:]=0
        return e

    def test_joint_gate_reciprocal_and_immutable(self):
        e=self.fixture();a,gate,g=controlled_evidence(e,1);b,other,h=controlled_evidence(e,-1)
        self.assertTrue(np.array_equal(gate,other))
        self.assertTrue(gate[4:13].all())
        self.assertFalse(gate[13:17].any())
        self.assertTrue(np.array_equal(a[~gate],e[~gate]))
        self.assertTrue(np.array_equal(b[~gate],e[~gate]))
        self.assertTrue(np.array_equal(a[:,14:],e[:,14:]))
        self.assertTrue(np.array_equal(a[:,[4,5,11,12]],e[:,[4,5,11,12]]))
        self.assertTrue(np.allclose(g[gate,0],np.exp(BOUND)))
        self.assertTrue(np.allclose(g[gate,1],np.exp(-BOUND)))
        self.assertTrue(np.allclose(g[gate,:2]*h[gate,:2],1))
        self.assertTrue(np.array_equal(a[:,0],a[:,1]))
        self.assertTrue(np.array_equal(a[:,7],a[:,8]))

    def test_causality_prefix(self):
        e=self.fixture();a,g,_=controlled_evidence(e,1)
        ap,gp,_=controlled_evidence(e[:20],1)
        self.assertTrue(np.array_equal(a[:20],ap))
        self.assertTrue(np.array_equal(g[:20],gp))
        changed=e.copy();changed[20:]=0;z,j,_=controlled_evidence(changed,1)
        self.assertTrue(np.array_equal(a[:20],z[:20]))
        self.assertTrue(np.array_equal(g[:20],j[:20]))

    def test_approved_identity_receipt_fail_closed(self):
        objects=[str(i) for i in range(24)]
        baseline={o:dict(input_sha256="a"*64,output_sha256="b"*64) for o in objects}
        rows=[dict(object=o,input_sha256="a"*64,identity_sha256="b"*64,evidence_sha256="c"*64,evidence_geometry=[1000,128]) for o in objects]
        r=dict(pins=PINS,trace_core_verified=True,synthetic_roundtrip=True,all24_identity_equal=True,rows=rows)
        data=json.dumps(r).encode()
        with patch("xcapture_causal_reachability.APPROVED_IDENTITY_SHA",sha(data)):
            self.assertEqual(approved_identity(data,sha(data),baseline,objects),r)
            with self.assertRaises(ValueError):approved_identity(data,"f"*64,baseline,objects)
            with self.assertRaises(ValueError):approved_identity(data,sha(data),baseline,list(reversed(objects)))
            with self.assertRaises(ValueError):approved_identity(data,sha(data),{o:dict(input_sha256="0"*64,output_sha256="b"*64) for o in objects},objects)
            with self.assertRaises(ValueError):approved_identity(data+b" ",sha(data),baseline,objects)

    def test_sparse_transient_metric(self):
        ref=np.zeros((1000*240,2),dtype=np.int16);ref[240:480]=1
        out=ref.copy();out[240:480]=0
        r=metrics(ref,out,np.zeros(1000,dtype=bool),np.zeros(1000,dtype=bool))
        self.assertEqual(r['strong_transient_hops'],2)
        self.assertEqual(r['reference_active_missed'],1)
        self.assertAlmostEqual(r['strong_transient_relative_error'],1)
        none=metrics(out,out,np.zeros(1000,dtype=bool),np.zeros(1000,dtype=bool))
        self.assertEqual(none['strong_transient_hops'],0)
        self.assertIsNone(none['strong_transient_relative_error'])

if __name__=="__main__":unittest.main()
