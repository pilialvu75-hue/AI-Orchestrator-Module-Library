"""Tiny numerical references; not trained architectures or GPU kernels."""
import math


def masked_attention(query, keys, values, indices):
    """Compute exact softmax over a caller-supplied mask, not mask selection."""
    if not keys or len(keys) != len(values) or not query or not values[0]:
        raise ValueError('invalid tensor shape')
    if any(len(k) != len(query) for k in keys) or any(len(v) != len(values[0]) for v in values):
        raise ValueError('invalid tensor shape')
    ids = list(indices)
    if not ids or len(set(ids)) != len(ids) or any(not 0 <= i < len(keys) for i in ids):
        raise ValueError('invalid attention mask')
    scores = [sum(a*b for a,b in zip(query,keys[i]))/math.sqrt(len(query)) for i in ids]
    maximum = max(scores)
    weights = [math.exp(s-maximum) for s in scores]
    total = sum(weights)
    return [sum(w*values[i][j] for i,w in zip(ids,weights))/total for j in range(len(values[0]))]


def gated_delta_step(state, key, value, decay, beta):
    """Scalar-gated matrix delta-rule reference: S'=decay*S+beta*k*(v-k^T*decay*S)."""
    if not key or not value or len(state) != len(key) or any(len(r) != len(value) for r in state):
        raise ValueError('invalid tensor shape')
    if not (0 <= decay <= 1 and 0 <= beta <= 1):
        raise ValueError('invalid gate')
    old = [[decay*x for x in row] for row in state]
    prediction = [sum(key[i]*old[i][j] for i in range(len(key))) for j in range(len(value))]
    return [[old[i][j]+beta*key[i]*(value[j]-prediction[j]) for j in range(len(value))]
            for i in range(len(key))]
