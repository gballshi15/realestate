import io


def tiny_jpeg() -> bytes:
    from PIL import Image

    buf = io.BytesIO()
    Image.new("RGB", (64, 96), (180, 190, 200)).save(buf, format="JPEG")
    return buf.getvalue()
