import io
import os
from PIL import Image, ImageDraw, ImageFont, ImageOps


def generate_watermarked_image(file_bytes_or_file, max_dimension=960, quality=55):
    """
    Given raw image bytes or file-like object:
    1. Opens and normalizes orientation via EXIF.
    2. Downscales image so max(width, height) <= max_dimension (lowers quality/resolution).
    3. Burns a permanent diagonal tiled watermark ('PREVIEW · VAULTWORK') into the pixel data.
    4. Compresses with lower quality (JPEG quality=55).
    5. Returns (bytes, mime_type, extension) or (None, None, None) on failure.
    """
    try:
        if isinstance(file_bytes_or_file, (bytes, bytearray)):
            stream = io.BytesIO(file_bytes_or_file)
        else:
            file_bytes_or_file.seek(0)
            stream = io.BytesIO(file_bytes_or_file.read())
            file_bytes_or_file.seek(0)

        with Image.open(stream) as img:
            # Handle EXIF orientation
            try:
                img = ImageOps.exif_transpose(img)
            except Exception:
                pass

            w, h = img.size

            # Downscale resolution
            if max(w, h) > max_dimension:
                scale = max_dimension / max(w, h)
                new_w = max(1, int(w * scale))
                new_h = max(1, int(h * scale))
                img = img.resize((new_w, new_h), Image.Resampling.LANCZOS)
                w, h = img.size

            img_rgba = img.convert('RGBA')
            watermark_layer = Image.new('RGBA', (w, h), (0, 0, 0, 0))

            font = ImageFont.load_default()
            text = 'PREVIEW · VAULTWORK'

            # Build a crisp rotated watermark stamp
            stamp_w = int(len(text) * 10) + 40
            stamp_h = 40
            stamp = Image.new('RGBA', (stamp_w, stamp_h), (0, 0, 0, 0))
            stamp_draw = ImageDraw.Draw(stamp)
            # Subtle drop shadow
            stamp_draw.text((10, 10), text, fill=(0, 0, 0, 70), font=font)
            # Semi-transparent white text
            stamp_draw.text((11, 11), text, fill=(255, 255, 255, 120), font=font)

            # Rotate stamp by -22 degrees (matches Figma UI rotation)
            rotated_stamp = stamp.rotate(-22, expand=True, resample=Image.Resampling.BICUBIC)
            rw, rh = rotated_stamp.size

            step_x = max(120, rw + 30)
            step_y = max(80, rh + 20)

            for y in range(-rh, h + rh, step_y):
                offset = (step_x // 2) if (y // step_y) % 2 == 1 else 0
                for x in range(-rw + offset, w + rw, step_x):
                    watermark_layer.alpha_composite(rotated_stamp, (x, y))

            combined = Image.alpha_composite(img_rgba, watermark_layer)
            out_bytes = io.BytesIO()
            combined.convert('RGB').save(out_bytes, format='JPEG', quality=quality, optimize=True)
            return out_bytes.getvalue(), 'image/jpeg', '.jpg'
    except Exception:
        return None, None, None
