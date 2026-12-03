"""Assignments dashboard (Epic #14, Feature #29). Prefix: /api/dashboard

Owners:
  ישראל — summary counters (#30)
  עמית  — urgency highlight (#31), full assignment details (#32)
Starts after the assignment shape in docs/firestore-schema.md is agreed.
"""
from fastapi import APIRouter

router = APIRouter(prefix="/api/dashboard", tags=["dashboard"])
