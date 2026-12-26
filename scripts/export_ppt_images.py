"""Download platform PPT originals without ASR, OCR, or an LLM API key."""

import argparse
from pathlib import Path
import sys
import time

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from src.api.icourse import ICourseClient
from src.api.webvpn import SecondFactorError, WebVPNSession
from src.data.ppt_images import archive_ppt_images


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--course-id", required=True)
    parser.add_argument("--sub-ids", default="", help="Comma-separated lecture IDs; empty exports all lectures")
    parser.add_argument("--output", default="ppt-images")
    parser.add_argument("--workers", type=int, default=8)
    args = parser.parse_args()
    if not 1 <= args.workers <= 20:
        parser.error("--workers must be between 1 and 20")
    selected = {value.strip() for value in args.sub_ids.split(",") if value.strip()}
    vpn = None
    try:
        for attempt in range(3):
            vpn = WebVPNSession()
            try:
                vpn.login()
                vpn.authenticate_icourse()
                break
            except SecondFactorError:
                raise
            except Exception:
                vpn.session.close()
                if attempt == 2:
                    raise
                time.sleep(5)
        client = ICourseClient(vpn)
        detail = client.get_course_detail(args.course_id)
        lectures = detail["lectures"]
        known = {str(lecture["sub_id"]) for lecture in lectures}
        if selected - known:
            parser.error("Unknown lecture IDs: " + ", ".join(sorted(selected - known)))
        failed = 0
        for lecture in lectures:
            sub_id = str(lecture["sub_id"])
            if selected and sub_id not in selected:
                continue
            items = client.get_ppt_list(args.course_id, sub_id)
            print(f"Downloading {lecture['sub_title']} [{sub_id}]: {len(items)} images", flush=True)
            rows = archive_ppt_images(client, args.course_id, sub_id, items, args.output,
                                      download_workers=args.workers)
            saved = sum(row["status"] == "saved" for row in rows)
            failed += len(rows) - saved
            print(f"{lecture['sub_title']} [{sub_id}]: {saved}/{len(rows)} images saved", flush=True)
        return 1 if failed else 0
    finally:
        if vpn is not None:
            vpn.session.close()


if __name__ == "__main__":
    raise SystemExit(main())
