# Serverless Image Resizer on AWS

A fully serverless pipeline that automatically generates thumbnails when an image is uploaded to S3 — no EC2, no servers, no SSH.

## Architecture

```
User → S3 (uploads/photo.jpg) → S3 Event Trigger → Lambda (Python + Pillow) → S3 (thumbs/photo.jpg)
```

1. A user (or app) uploads an image to the `uploads/` prefix of an S3 bucket.
2. The upload fires an S3 `ObjectCreated` event, scoped to the `uploads/` prefix only.
3. An AWS Lambda function (Python 3.12, Pillow layer) is invoked automatically.
4. The function resizes the image to a 300×300 bounding box (aspect ratio preserved), handling edge cases like EXIF rotation, transparent PNGs, and multiple image formats.
5. The resized image is written back to the `thumbs/` prefix of the same bucket.

## Why this project

Event-driven architecture is the backbone of modern cloud systems — the same pattern (S3 → Lambda) powers image pipelines at companies like Instagram and most e-commerce product galleries. This project demonstrates:

- **Event-driven design** — reacting to an S3 event instead of polling or running a server 24/7
- **IAM least-privilege thinking** — a scoped execution role for Lambda
- **Defensive engineering** — handling corrupt files, HEIC photos, transparency, rotated images, and infinite-loop prevention (the trigger is prefix-scoped so the output never re-triggers itself)
- **Cost efficiency** — pay only per invocation; nothing runs when idle

## Tech stack

| Component | Service |
|---|---|
| Storage | Amazon S3 |
| Compute | AWS Lambda (Python 3.12) |
| Image processing | Pillow (via Klayers Lambda Layer) |
| Permissions | IAM (scoped execution role) |
| Monitoring | Amazon CloudWatch Logs |

## Key engineering details

- **`unquote_plus()`** on the S3 object key — S3 event keys are URL-encoded, so filenames with spaces need decoding before `get_object` will find them.
- **`ImageOps.exif_transpose()`** — corrects phone photos that would otherwise render sideways, since rotation is stored in EXIF metadata, not the pixel data.
- **Format-aware output** — PNGs stay PNG (preserving transparency for logos/screenshots), everything else normalizes sensibly, with `ContentType` set correctly so browsers render the thumbnail inline.
- **`thumbs/` early-return + prefix-scoped trigger** — two independent safeguards against the classic S3-to-Lambda infinite loop.

## Result

| Original (`uploads/`) | Thumbnail (`thumbs/`) |
|---|---|
| ![uploads](docs/uploads-folder.jpg.jpeg) | ![thumbs](docs/thumbs-folder.jpeg) |

## Possible extensions

- Multiple output sizes (small/medium/large) in a single invocation
- Convert all outputs to WebP for smaller file sizes
- Watermarking with Pillow's `ImageDraw`
- SNS notification on thumbnail creation

## Deploy it yourself

1. Create an S3 bucket with `uploads/` and `thumbs/` prefixes.
2. Create an IAM role for Lambda with S3 read/write and CloudWatch Logs permissions.
3. Create a Lambda function (Python 3.12), paste in [`src/lambda_function.py`](src/lambda_function.py), and attach a Pillow layer.
4. Set memory to 512 MB and timeout to 30 seconds.
5. Add an S3 trigger on `ObjectCreated` events, scoped to the `uploads/` prefix.
6. Upload an image to `uploads/` and check `thumbs/`.

---

Built as part of the AWS Cloud Bootcamp by [cloudwithshad](https://www.youtube.com/@cloudwithshad).
