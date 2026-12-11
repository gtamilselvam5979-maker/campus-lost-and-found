
from PIL import Image, ImageOps


def get_image_hash(image_path):
    """
    Create a simple perceptual hash using image differences.
    """
    try:
        with Image.open(image_path) as image:
            image = ImageOps.exif_transpose(image)
            image = image.convert("L")
            image = image.resize((9, 8))

            pixels = list(image.getdata())
            image_hash = 0

            for row in range(8):
                for col in range(8):
                    left = pixels[row * 9 + col]
                    right = pixels[row * 9 + col + 1]

                    image_hash <<= 1

                    if left > right:
                        image_hash |= 1

            return image_hash

    except Exception as error:
        raise ValueError(f"Could not process image: {error}")


def compare_images(image_path_1, image_path_2):
    """
    Return approximate visual similarity as a percentage.
    """
    hash_1 = get_image_hash(image_path_1)
    hash_2 = get_image_hash(image_path_2)

    difference = (hash_1 ^ hash_2).bit_count()
    similarity = ((64 - difference) / 64) * 100

    return round(similarity, 2)
