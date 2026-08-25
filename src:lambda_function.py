# Lambda handler — resizes images dropped into uploads/ and writes thumbnails to thumbs/
# Handles JPEG, PNG (with transparency), WebP, GIF, BMP, TIFF, CMYK, palette images, rotated phone photos.
import io
import os
import logging
from urllib.parse import unquote_plus

import boto3
from PIL import Image, ImageOps, UnidentifiedImageError

# Raise Pillow's decompression-bomb safety limit (default ~89M pixels) so big legit images work.
Image.MAX_IMAGE_PIXELS = 200_000_000

logger = logging.getLogger()
logger.setLevel(logging.INFO)

s3 = boto3.client('s3')

# What we'll write for each input format. Unknown formats fall back to JPEG.
FORMAT_MAP = {
    'JPEG': ('JPEG', 'image/jpeg', '.jpg'),
    'PNG':  ('PNG',  'image/png',  '.png'),   # keeps transparency
    'WEBP': ('WEBP', 'image/webp', '.webp'),
    'GIF':  ('JPEG', 'image/jpeg', '.jpg'),   # first frame only
    'BMP':  ('JPEG', 'image/jpeg', '.jpg'),
    'TIFF': ('JPEG', 'image/jpeg', '.jpg'),
}

THUMB_MAX = (300, 300)   # max width/height — aspect ratio preserved
JPEG_QUALITY = 85


def lambda_handler(event, context):
    for record in event['Records']:
        bucket = record['s3']['bucket']['name']
        key = unquote_plus(record['s3']['object']['key'])

        # Defence in depth — never resize our own output
        if key.startswith('thumbs/'):
            logger.info(f"Skipping {key} (already a thumbnail)")
            continue

        try:
            process_image(bucket, key)
        except UnidentifiedImageError:
            logger.warning(f"Skipping {key}: not a recognised image (HEIC, corrupt, or not an image)")
            continue
        except Exception as e:
            logger.exception(f"Failed on {key}: {e}")
            raise  # let S3 retry transient issues

    return {'statusCode': 200, 'body': 'done'}


def process_image(bucket, key):
    logger.info(f"Reading s3://{bucket}/{key}")
    response = s3.get_object(Bucket=bucket, Key=key)
    img = Image.open(io.BytesIO(response['Body'].read()))

    input_format = img.format
    logger.info(f"Input: format={input_format}, mode={img.mode}, size={img.size}")

    # Apply EXIF orientation so phone photos aren't sideways
    img = ImageOps.exif_transpose(img)

    out_format, out_content_type, out_ext = FORMAT_MAP.get(
        input_format, ('JPEG', 'image/jpeg', '.jpg')
    )

    img = convert_mode(img, out_format)

    # Resize — thumbnail() preserves aspect ratio in-place
    img.thumbnail(THUMB_MAX, Image.Resampling.LANCZOS)

    buf = io.BytesIO()
    save_kwargs = {'format': out_format, 'optimize': True}
    if out_format == 'JPEG':
        save_kwargs['quality'] = JPEG_QUALITY
    img.save(buf, **save_kwargs)
    buf.seek(0)

    base = os.path.splitext(os.path.basename(key))[0]
    out_key = f"thumbs/{base}{out_ext}"
    s3.put_object(
        Bucket=bucket,
        Key=out_key,
        Body=buf,
        ContentType=out_content_type,
    )
    logger.info(f"Wrote s3://{bucket}/{out_key} ({out_content_type})")


def convert_mode(img, out_format):
    """Convert image mode so it can be safely saved in the chosen output format."""
    if out_format == 'JPEG':
        if img.mode in ('RGBA', 'LA'):
            bg = Image.new('RGB', img.size, (255, 255, 255))
            bg.paste(img, mask=img.split()[-1])
            return bg
        if img.mode == 'P':
            img = img.convert('RGBA')
            bg = Image.new('RGB', img.size, (255, 255, 255))
            bg.paste(img, mask=img.split()[-1])
            return bg
        if img.mode != 'RGB':
            return img.convert('RGB')
        return img

    if out_format == 'PNG':
        if img.mode == 'CMYK':
            return img.convert('RGB')
        return img

    if out_format == 'WEBP':
        if img.mode == 'P':
            return img.convert('RGBA')
        if img.mode == 'CMYK':
            return img.convert('RGB')
        return img

    return img
