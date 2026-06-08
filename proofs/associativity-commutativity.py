import sys
from collections import deque

def count_reachable_states(n: int):
    """
    BFS enumeration of all reachable states using only head actions
    for an associative-commutative message concatenation operator.

    Bit layout: 
        bits 0 .. n-1 = extracted heads (0 = not extracted, 1 = extracted).

    The current remaining concatenation is implicitly known (AC theory).

    Returns (enumerated_count, formula_2^n).
    """
    if n < 1:
        return 0, 0

    start = 0
    visited = set()
    queue = deque([start])
    visited.add(start)

    while queue:
        current = queue.popleft()

        for i in range(n):
            if (current & (1 << i)) == 0:
                new_mask = current | (1 << i)
                if new_mask not in visited:
                    visited.add(new_mask)
                    queue.append(new_mask)

    enumerated = len(visited)
    formula = 1 << n

    return enumerated, formula


if __name__ == "__main__":
    if len(sys.argv) > 1:
        n = int(sys.argv[1])
    else:
        n = int(input("Enter list size n: ") or 3)

    count, formula = count_reachable_states(n)
    print(f"For a sequence of length n = {n}")
    print(f"Number of states generated = {count}")
    print(f"Closed-form formula 2^n = {formula}")