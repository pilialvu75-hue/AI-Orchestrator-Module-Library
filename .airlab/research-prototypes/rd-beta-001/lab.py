"""AIVEXUS R&D beta 0.1.0: isolated, standard-library research utilities."""
import argparse
from collections import OrderedDict
import hashlib
import json
import mmap
from pathlib import Path
import random
import re
import subprocess
import tempfile
import time

VERSION = '0.1.0-beta.1'


class RecordStore:
    """Fixed-size immutable records; bounded Python payload cache, not an RSS cap."""
    def __init__(self, path, size, budget, digests):
        if size <= 0 or budget < 0 or not digests:
            raise ValueError('invalid store geometry or budget')
        self.size, self.budget = size, budget
        self.digests = tuple(digests)
        self.cache = OrderedDict()
        self.cached = self.hits = self.misses = self.evictions = 0
        self.file = Path(path).open('rb')
        try:
            if self.file.seek(0, 2) != size * len(self.digests):
                raise ValueError('record file length mismatch')
            self.map = mmap.mmap(self.file.fileno(), 0, access=mmap.ACCESS_READ)
        except BaseException:
            self.file.close()
            raise

    def get(self, index):
        if not isinstance(index, int) or not 0 <= index < len(self.digests):
            raise IndexError(index)
        if index in self.cache:
            self.hits += 1
            self.cache.move_to_end(index)
            return self.cache[index]
        self.misses += 1
        start = index * self.size
        data = self.map[start:start + self.size]
        if hashlib.sha256(data).hexdigest() != self.digests[index]:
            raise ValueError('record integrity failure')
        if self.size <= self.budget:
            while self.cached + self.size > self.budget:
                self.cache.popitem(last=False)
                self.cached -= self.size
                self.evictions += 1
            self.cache[index] = data
            self.cached += self.size
        return data

    def stats(self):
        return dict(hits=self.hits, misses=self.misses, evictions=self.evictions,
                    cached_payload_bytes=self.cached, budget_bytes=self.budget)

    def __enter__(self):
        return self

    def __exit__(self, *_):
        self.cache.clear()
        self.cached = 0
        self.map.close()
        self.file.close()


def make_records(path, count, size, seed=7):
    rng = random.Random(seed)
    digests = []
    with Path(path).open('wb') as f:
        for _ in range(count):
            data = rng.randbytes(size)
            f.write(data)
            digests.append(hashlib.sha256(data).hexdigest())
    return digests


def replay(routes, capacity):
    """Expert-ID LRU replay; no tensors or GPU execution."""
    if capacity < 0:
        raise ValueError('negative capacity')
    cache = OrderedDict()
    hits = misses = evictions = 0
    for expert in routes:
        if expert in cache:
            hits += 1
            cache.move_to_end(expert)
        else:
            misses += 1
            if capacity:
                if len(cache) == capacity:
                    cache.popitem(last=False)
                    evictions += 1
                cache[expert] = None
    return dict(capacity=capacity, hits=hits, misses=misses, evictions=evictions)


def ngram_replay(tokens, n=3, draft=8, history_limit=2048):
    """Offline exact greedy-reference replay; NOT model inference or speed test."""
    if min(n, draft, history_limit) <= 0 or history_limit < n + draft:
        raise ValueError('invalid replay settings')
    tokens = list(tokens)
    pos = proposed = accepted = rounds = 0
    output = []
    while pos < len(tokens):
        rounds += 1
        history = output[-history_limit:]
        proposal = []
        if len(history) >= n:
            key = history[-n:]
            for i in range(len(history) - n - 1, -1, -1):
                if history[i:i+n] == key:
                    proposal = history[i+n:i+n+draft]
                    break
        proposal = proposal[:len(tokens)-pos]
        proposed += len(proposal)
        matched = 0
        for token in proposal:
            if token != tokens[pos+matched]:
                break
            matched += 1
        accepted += matched
        output.extend(proposal[:matched])
        pos += matched
        if pos < len(tokens):
            output.append(tokens[pos])
            pos += 1
    assert output == tokens
    return dict(tokens=len(tokens), proposed=proposed, accepted=accepted,
                replay_rounds=rounds, baseline_rounds=len(tokens), exact=True)


def inspect_help(help_text):
    flags = ('--spec-type', '--moe-cache-mib', '--cpu-moe', '--n-cpu-moe',
             '--load-mode', '--mmap', '--cache-type-k', '--cache-type-v')
    return dict(flags={flag: bool(re.search(r'(?<![\w-])'+re.escape(flag)+r'(?![\w-])', help_text))
                       for flag in flags}, ngram='ngram' in help_text.lower(),
                mtp='draft-mtp' in help_text.lower())


def probe(binary):
    result = subprocess.run([str(Path(binary).resolve()), '--help'], capture_output=True,
                            text=True, errors='replace', timeout=30, check=False)
    if result.returncode != 0:
        raise RuntimeError(f'backend help failed: exit {result.returncode}')
    return inspect_help(result.stdout + '\n' + result.stderr)


def benchmark():
    rng = random.Random(31)
    routes = [rng.randrange(8) if rng.random() < .9 else rng.randrange(128) for _ in range(2500)]
    with tempfile.TemporaryDirectory() as td:
        path = Path(td)/'records.bin'
        size = 65536
        digests = make_records(path, 128, size)
        runs = []
        for budget in (0, 4*size, 16*size):
            with RecordStore(path, size, budget, digests) as store:
                start = time.perf_counter()
                for index in routes:
                    store.get(index)
                runs.append(dict(store.stats(), seconds=round(time.perf_counter()-start, 6)))
    repeated = list(('def f ( x ) : return x + 1 ; '*100).split())
    unique = list(range(500))
    return dict(version=VERSION, scope='synthetic local file + offline replay, no LLM/GPU',
                file_bytes=128*size, requests=len(routes), store=runs,
                moe=[replay(routes, n) for n in (0, 4, 16)],
                ngram=dict(repetitive=ngram_replay(repeated), unique=ngram_replay(unique)))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--probe', metavar='TRUSTED_LOCAL_LLAMA_BINARY')
    args = parser.parse_args()
    print(json.dumps(probe(args.probe) if args.probe else benchmark(), indent=2))


if __name__ == '__main__':
    main()
