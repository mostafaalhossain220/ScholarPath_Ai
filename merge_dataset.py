
import csv
import shutil
from pathlib import Path

old_file = Path("data/opportunities.csv")
new_file = Path("data/public_health_opportunities.csv")
backup_file = Path("data/opportunities_backup.csv")

if not old_file.exists():
    raise FileNotFoundError("Existing opportunities.csv not found.")

if not new_file.exists():
    raise FileNotFoundError("Public Health dataset not found.")

# Read existing dataset
with old_file.open(encoding="utf-8-sig", newline="") as f:
    reader = csv.DictReader(f)
    columns = reader.fieldnames
    old_rows = list(reader)

if not columns or not old_rows:
    raise ValueError("Existing dataset is empty.")

# Read Public Health dataset
with new_file.open(encoding="utf-8-sig", newline="") as f:
    reader = csv.DictReader(f)

    if reader.fieldnames != columns:
        raise ValueError(
            f"CSV columns do not match!\n"
            f"Existing: {columns}\n"
            f"New: {reader.fieldnames}"
        )

    new_rows = list(reader)

# Create backup before modifying original file
shutil.copy2(old_file, backup_file)

# Find existing records
merged = old_rows.copy()

seen = {
    (
        r["title"].strip().lower(),
        r["provider"].strip().lower(),
        r["degree_level"].strip().lower()
    )
    for r in merged
}

# Merge new records
added = 0
skipped = 0

for row in new_rows:
    key = (
        row["title"].strip().lower(),
        row["provider"].strip().lower(),
        row["degree_level"].strip().lower()
    )

    if key not in seen:
        merged.append(row)
        seen.add(key)
        added += 1
    else:
        skipped += 1

# Save merged dataset
with old_file.open("w", encoding="utf-8-sig", newline="") as f:
    writer = csv.DictWriter(f, fieldnames=columns)
    writer.writeheader()
    writer.writerows(merged)

print("========== MERGE SUMMARY ==========")
print("Old CSV records:", len(old_rows))
print("Public Health records:", len(new_rows))
print("Added records:", added)
print("Skipped duplicates:", skipped)
print("Final CSV records:", len(merged))
print("Backup created:", backup_file)
