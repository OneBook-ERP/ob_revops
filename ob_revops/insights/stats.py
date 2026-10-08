"""Small arithmetic that never divides by zero and rounds the same way everywhere."""

from collections import defaultdict
from statistics import mean, median


def ratio(part, whole, places=4):
	"""part / whole, or None when there is nothing to divide by."""
	if not whole or part is None:
		return None
	return round(part / whole, places)


def cost_per(amount, count):
	"""Cost per unit; None when nothing was spent, so a free channel never reads as ₹0 CPL."""
	return money(ratio(amount, count, places=2)) if amount else None


def money(value):
	return round(value, 2) if value is not None else None


def average(values, places=1):
	values = [v for v in values if v is not None]
	return round(mean(values), places) if values else None


def middle(values, places=1):
	values = [v for v in values if v is not None]
	return round(median(values), places) if values else None


def days_between(start, end):
	return (end - start).total_seconds() / 86400


def hours_between(start, end):
	return (end - start).total_seconds() / 3600


def group_by(rows, key):
	grouped = defaultdict(list)
	for row in rows or []:
		grouped[key(row)].append(row)
	return grouped
