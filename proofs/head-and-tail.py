import sys
from collections import deque

def count_reachable_states(n: int):
    """
    BFS enumeration of all reachable states using only head/tail actions.

    Bit layout:
        bits 0..n-1   = suffixes[0..n-1] (0 = full list)
        bits n..2n-1 = heads[0..n-1]

    Returns (enumerated_count, formula_2^{n+1}-2).
    """
    if n == 0:
        return 0, 0

    start = 1 << 0
    visited = set()
    queue = deque([start])
    visited.add(start)

    while queue:
        current = queue.popleft()

        for i in range(n):
            if (current & (1 << i)) != 0:
                head_bit = 1 << (n + i)

                if (current & head_bit) == 0:
                    new_mask = current | head_bit

                    if new_mask not in visited:
                        visited.add(new_mask)
                        queue.append(new_mask)

                if i < n - 1:
                    next_suf_bit = 1 << (i + 1)

                    if (current & next_suf_bit) == 0:
                        new_mask = current | next_suf_bit
                        
                        if new_mask not in visited:
                            visited.add(new_mask)
                            queue.append(new_mask)

    enumerated = len(visited)
    formula = (1 << (n + 1)) - 2

    return enumerated, formula


if __name__ == "__main__":
    if len(sys.argv) > 1:
        n = int(sys.argv[1])
    else:
        n = int(input("Enter list size n: ") or 3)

    count, formula = count_reachable_states(n)
    print(f"For a sequence of length n = {n}")
    print(f"Number of states generated = {count}")
    print(f"Closed-form formula 2^(n+1) - 2 = {formula}")