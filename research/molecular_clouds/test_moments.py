import unittest
import numpy as np
from mcl import masked_moments, channel_widths


class MomentTests(unittest.TestCase):
    def test_gaussian_like_symmetric(self):
        data = np.array([1., 2., 1.])[:,None,None]
        m0, m1, sigma = masked_moments(data, [-1, 0, 1], np.ones_like(data,bool))
        self.assertAlmostEqual(m0.item(), 4)
        self.assertAlmostEqual(m1.item(), 0)
        self.assertAlmostEqual(sigma.item(), np.sqrt(0.5))

    def test_descending_axis(self):
        x = np.array([1., 2., 3.])[:,None,None]
        a = masked_moments(x, [-2, 0, 2], np.ones_like(x,bool))
        b = masked_moments(x[::-1], [2, 0, -2], np.ones_like(x,bool))
        for i,j in zip(a,b): np.testing.assert_allclose(i,j)

    def test_missing_pixels(self):
        x = np.array([np.nan, 2.])[:,None,None]
        a = masked_moments(x, [0,1], np.zeros_like(x,bool))
        self.assertTrue(all(np.isnan(z).all() for z in a))
        b = masked_moments(x, [0,1], np.ones_like(x,bool))
        self.assertAlmostEqual(b[0].item(), 2)
        self.assertAlmostEqual(b[1].item(), 1)

    def test_irregular_channel_spacing(self):
        np.testing.assert_allclose(channel_widths([0,1,3]), [1,1.5,2])
        with self.assertRaises(ValueError): channel_widths([0,1,1])

    def test_negative_signed_m0_convention(self):
        x = np.array([-1., 3.])[:,None,None]
        a = masked_moments(x, [0,1], np.ones_like(x,bool))
        self.assertAlmostEqual(a[0].item(), 2)
        self.assertAlmostEqual(a[1].item(), 1)
        with self.assertRaises(ValueError): masked_moments(x, [0,1], np.ones_like(x))


if __name__ == '__main__':
    unittest.main()
