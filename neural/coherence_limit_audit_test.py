import unittest
import torch
from coherence_limit_audit import disk_project


class DiskProjectionTest(unittest.TestCase):
    def test_source_cancellation_is_outside_complementary_disk(self):
        # True effect +1 and nuisance -0.9 yield only +0.1 observed.
        # Exact effect ratio +10 cannot satisfy both non-expansion bounds.
        mixed = torch.tensor([.1 + 0j])
        clean = torch.tensor([1 + 0j])
        limited = mixed * disk_project(clean / mixed)
        torch.testing.assert_close(limited, mixed)
        self.assertGreater((clean - limited).abs().item(), .89)

    def test_projection_is_inside_both_source_bounds(self):
        rng = torch.Generator().manual_seed(31)
        ratios = torch.randn(1000, generator=rng) + 1j * torch.randn(1000, generator=rng)
        projected = disk_project(ratios)
        self.assertTrue(((projected - .5).abs() <= .500001).all())
        self.assertTrue((projected.abs() <= 1.000001).all())
        self.assertTrue(((1 - projected).abs() <= 1.000001).all())
        torch.testing.assert_close(disk_project(projected), projected)
        inside = (ratios - .5).abs() <= .5
        torch.testing.assert_close(projected[inside], ratios[inside])
