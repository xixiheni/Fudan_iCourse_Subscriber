"""Export only the selected course's text, encrypted to a local public key."""

import base64
import json
from pathlib import Path
import sqlite3

from Crypto.Cipher import AES, PKCS1_OAEP
from Crypto.PublicKey import RSA
from Crypto.Random import get_random_bytes


db_path = Path("data/icourse.db")
if not db_path.exists():
    print("No database to export")
    raise SystemExit(0)

with sqlite3.connect(db_path) as db:
    db.row_factory = sqlite3.Row
    lectures = [dict(row) for row in db.execute(
        "SELECT sub_id,sub_title,date,transcript,summary,error_msg,error_stage "
        "FROM lectures WHERE course_id=? ORDER BY date,sub_title", ("38346",)
    )]
    for lecture in lectures:
        lecture["ppt_pages"] = [dict(row) for row in db.execute(
            "SELECT page_num,text,ocr_status FROM ppt_pages WHERE sub_id=? "
            "ORDER BY page_num", (lecture["sub_id"],)
        )]

payload = json.dumps(lectures[-4:], ensure_ascii=False).encode("utf-8")
public_key = RSA.import_key(Path("scripts/course38346-public.pem").read_bytes())
data_key = get_random_bytes(32)
wrapped_key = PKCS1_OAEP.new(public_key).encrypt(data_key)
cipher = AES.new(data_key, AES.MODE_GCM)
ciphertext, tag = cipher.encrypt_and_digest(payload)
encode = lambda data: base64.b64encode(data).decode("ascii")
Path("data/course38346.enc.json").write_text(json.dumps({
    "wrapped_key": encode(wrapped_key),
    "nonce": encode(cipher.nonce),
    "tag": encode(tag),
    "ciphertext": encode(ciphertext),
}), encoding="utf-8")
print("Exported encrypted records:", len(lectures[-4:]))
for row in lectures[-4:]:
    print(row["sub_title"], "transcript characters:", len(row["transcript"] or ""),
          "OCR pages:", len(row["ppt_pages"]), "error stage:", row["error_stage"] or "none")
