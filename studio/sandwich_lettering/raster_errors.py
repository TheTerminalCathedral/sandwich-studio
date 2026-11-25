"""What the picture renderer reported, in words."""
import re

RASTER = {'ARTWORK_ROTATED_BY_EXIF': 'the page artwork is stored in a rotated position and relies on a rotation flag. Save an upright copy with the same pixel size and use Replace artwork, or make a new page.',
          'ARTWORK_FORMAT_NOT_SUPPORTED': 'the page artwork is not a readable PNG or JPEG picture. Restore the file, or use Replace artwork.',
          'ART_PATH_ESCAPES_PROJECT_ROOT': 'the page artwork is outside the project folder.', 'NATIVE_PHYSICAL_MAPPING_FAILED': 'the lettering could not be drawn at the print size.'}


def raster_reason(stderr):
    """Why a picture could not be drawn, in words, from the renderer's own error line (never from a path in it)."""
    m = re.search(r'(?m)^(?:Error: )([A-Z][A-Z_]{5,})(?![A-Za-z0-9_.\\/-])', stderr.decode('utf-8', 'replace')); code = m.group(1) if m and m.group(1) in RASTER else None
    return f'{code}: {RASTER[code]}' if code else 'the picture could not be drawn. Try again; if it happens again, run the doctor.'
