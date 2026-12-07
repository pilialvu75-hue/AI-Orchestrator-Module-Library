import tempfile
from pathlib import Path
import unittest
from lab import RecordStore, make_records, replay, ngram_replay, inspect_help


class LabTests(unittest.TestCase):
    def test_cache_integrity_and_lru(self):
        with tempfile.TemporaryDirectory() as td:
            path = Path(td)/'records'
            hashes = make_records(path, 4, 64)
            with RecordStore(path, 64, 128, hashes) as s:
                first = s.get(0)
                s.get(1)
                self.assertEqual(first, s.get(0))
                s.get(2)
                self.assertEqual(list(s.cache), [0, 2])
                self.assertEqual(s.stats(), dict(hits=1, misses=3, evictions=1,
                    cached_payload_bytes=128, budget_bytes=128))
                with self.assertRaises(IndexError):
                    s.get(-1)
    def test_zero_budget(self):
        with tempfile.TemporaryDirectory() as td:
            path = Path(td)/'records'
            hashes = make_records(path, 1, 64)
            with RecordStore(path, 64, 63, hashes) as s:
                self.assertEqual(s.get(0), s.get(0))
                self.assertEqual(s.stats()['cached_payload_bytes'], 0)
                self.assertEqual(s.stats()['misses'], 2)
    def test_corruption_and_truncation(self):
        with tempfile.TemporaryDirectory() as td:
            path = Path(td)/'records'
            hashes = make_records(path, 1, 64)
            path.write_bytes(b'\0'*64)
            with RecordStore(path, 64, 64, hashes) as s:
                with self.assertRaises(ValueError):
                    s.get(0)
            path.write_bytes(b'\0')
            with self.assertRaises(ValueError):
                RecordStore(path, 64, 64, hashes)
    def test_moe_replay(self):
        self.assertEqual(replay([0,1,0,2,1],2),dict(capacity=2,hits=1,misses=4,evictions=2))
        self.assertEqual(replay([0,0],0)['misses'],2)
        with self.assertRaises(ValueError):
            replay([], -1)
    def test_repeated_and_unique(self):
        r = ngram_replay([1,2,3,4]*100)
        self.assertTrue(r['exact'])
        self.assertGreater(r['accepted'],0)
        self.assertLess(r['replay_rounds'],r['baseline_rounds'])
        u = ngram_replay(range(100))
        self.assertEqual(u['accepted'],0)
        self.assertEqual(u['replay_rounds'],100)
    def test_mismatch_and_invalid(self):
        self.assertTrue(ngram_replay([1,2,3,4,1,2,3,9]*20)['exact'])
        with self.assertRaises(ValueError):
            ngram_replay([],n=0)
    def test_help_probe(self):
        r=inspect_help('--no-mmap --n-cpu-moe N --spec-type ngram-simple,draft-mtp')
        self.assertFalse(r['flags']['--mmap'])
        self.assertFalse(r['flags']['--cpu-moe'])
        self.assertTrue(r['flags']['--n-cpu-moe'])
        self.assertTrue(r['ngram'] and r['mtp'])


if __name__ == '__main__':
    unittest.main()
