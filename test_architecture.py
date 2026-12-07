import unittest
from architecture import masked_attention, gated_delta_step


class ArchitectureTests(unittest.TestCase):
    def test_mask(self):
        q=[1.,2.]; k=[[1.,0.],[0.,1.],[100.,100.]]; v=[[2.,4.],[6.,8.],[999.,999.]]
        self.assertEqual(masked_attention(q,k,v,[0]),v[0])
        self.assertEqual(masked_attention(q,k,v,[0,1]),masked_attention(q,k[:2],v[:2],[0,1]))
        with self.assertRaises(ValueError):
            masked_attention(q,k,v,[0,0])
    def test_delta_update(self):
        s=[[0.,0.],[0.,0.]]
        s=gated_delta_step(s,[1.,0.],[3.,5.],1.,1.)
        self.assertEqual(s,[[3.,5.],[0.,0.]])
        self.assertEqual(gated_delta_step(s,[1.,0.],[7.,9.],1.,1.),[[7.,9.],[0.,0.]])
        self.assertEqual(gated_delta_step(s,[0.,1.],[7.,9.],0.5,0.),[[1.5,2.5],[0.,0.]])
        with self.assertRaises(ValueError):
            gated_delta_step(s,[1.,0.],[0.,0.],1.2,0.)
