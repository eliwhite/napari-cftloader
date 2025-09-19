try:
    from ._version import version as __version__
except ImportError:
    __version__ = "unknown"


from ._reader import napari_get_reader, register_fire_colormap
from ._writer import write_multiple, write_single_image
from ._widget import CFTDatasetLoader, create_cft_widget

# Register the fire colormap automatically when the plugin is loaded
register_fire_colormap()

__all__ = (
    "napari_get_reader",
    "write_single_image",
    "write_multiple",
    "CFTDatasetLoader",
    "create_cft_widget",
)
