import sys
from collections import deque

def count_reachable_states(n: int):
    """
    BFS enumeration of all reachable states using only head/tail actions
    for right-associative message concatenation (gather parsing in Maude).

    Bit layout:
        bits 0 .. n-1     = heads[0..n-1]   (0 = outermost head a1, ... , n-1 = innermost an)
        bits n .. 2*n-2   = suffixes[0..n-2] (0 = full concat Sn, ... , n-2 = innermost concat S2)

    Returns (enumerated_count, formula_3*2^{n-1}-2).
    """
    if n < 1:
        return 0, 0

    start = 1 << (0 if n == 1 else n)

    visited = set()
    queue = deque([start])
    visited.add(start)

    while queue:
        current = queue.popleft()

        for j in range(n - 1):
            suf_bit = n + j

            if (current & (1 << suf_bit)) != 0:
                head_bit = j

                if (current & (1 << head_bit)) == 0:
                    new_mask = current | (1 << head_bit)

                    if new_mask not in visited:
                        visited.add(new_mask)
                        queue.append(new_mask)

                if j < n - 2:
                    next_suf_bit = n + j + 1

                    if (current & (1 << next_suf_bit)) == 0:
                        new_mask = current | (1 << next_suf_bit)

                        if new_mask not in visited:
                            visited.add(new_mask)
                            queue.append(new_mask)
                else:
                    innermost_head_bit = n - 1
                    if (current & (1 << innermost_head_bit)) == 0:
                        new_mask = current | (1 << innermost_head_bit)
                        if new_mask not in visited:
                            visited.add(new_mask)
                            queue.append(new_mask)

    enumerated = len(visited)
    formula = 3 * (1 << (n - 1)) - 2

    return enumerated, formula


if __name__ == "__main__":
    if len(sys.argv) > 1:
        n = int(sys.argv[1])
    else:
        n = int(input("Enter list size n: ") or 3)

    count, formula = count_reachable_states(n)
    print(f"For a sequence of length n = {n}")
    print(f"Number of states generated = {count}")
    print(f"Closed-form formula 3 * 2^(n-1) - 2 = {formula}")