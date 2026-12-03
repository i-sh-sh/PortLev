"""Moodle sync (Epic #63). Prefix: /api/moodle

Owners: אוראל + יהונתן
  #65 connect with personal token      #66 connection errors
  #76 secure token storage per user    #69 active-semester courses
  #71 import assignments               #72 submission status
Moodle is READ-ONLY: never write to the institution's Moodle.
"""
from fastapi import APIRouter

router = APIRouter(prefix="/api/moodle", tags=["moodle"])
