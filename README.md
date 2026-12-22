# Smart Lab Equipment Kit Allocator

A system for allocating limited equipment kits to lab groups based on their experiment requirements.

## How to Run

```
pip install pandas
python app.py

```

If Tkinter is not installed on Linux: `sudo apt install python3-tk`

To run the tests: `python test_allocator.py`

## Files

| File | Description |
| --- | --- |
| `allocator.py` | CSP model and backtracking |
| `app.py` | Tkinter interface |
| `test_allocator.py` | Automated tests |
| `data/groups.csv` | 24 groups and experiments |
| `data/kits.csv` | 8 kits (K8 under maintenance) |
| `data/demo_*.csv` | Small demo with 5 groups and 3 kits |

## Dataset

* `required_tools`: Tools separated by `;`.
* `available_kit`: Kits that a group is allowed to use, e.g., `K1;K2`. Use `ANY` if all kits are allowed.
* `time_slot`: e.g., `Slot-1`.
* Kit `status`: `available` or `maintenance`.

The dataset is created as a sample. Replace it with your own lab's actual tools.

## CSP Model

* **Variable:** Each lab group.
* **Domain:** All possible `(time slot, kit)` pairs for a given group. The kit must be available, approved for the group, and contain all required tools.
* **Constraint:** Two groups cannot be assigned the same kit in the same time slot.

## Backtracking

1. The group with the fewest available options is selected first (MRV – Minimum Remaining Values).
2. It is assigned a kit. The kit with the fewest extra (unused) tools is tried first.
3. That `(slot, kit)` pair is removed from the domains of the remaining groups (forward checking).
4. If this path does not yield a good result, the kit is released and the next option is tried (backtracking).
5. If it is not possible to assign a kit to every group, the allocation that serves the maximum number of groups is kept.

The search stops at 200,000 nodes so the window doesn't freeze. If it hits this limit, a message at the bottom will indicate that a better allocation may exist.

## Sample Results

| Dataset | Fixed Slot (No Rescheduling) | Flexible Slot (Rescheduling Allowed) |
| --- | --- | --- |
| Demo (5 groups, 3 kits) | 4/5 | 5/5 |
| Full (24 groups, 8 kits) | 21/24 | 22/24 |

In the full dataset, G23 and G24 are intentionally configured to demonstrate unavailable equipment.

## Limitations

* Each group receives only one kit; multiple kits are not combined.
* The system checks whether a tool is present, not its quantity.
* When slot rescheduling is enabled, a group's original slot is tried first, though it is not guaranteed to minimize the number of groups moved.