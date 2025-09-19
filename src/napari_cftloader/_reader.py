"""
This module provides CFT (Custom Fluorescence Tomography) dataset readers for napari.

It implements the Reader specification for CFT datasets.
see: https://napari.org/stable/plugins/building_a_plugin/guides.html#readers
"""

import json
import os
from pathlib import Path
from typing import List, Union, Optional, Any, Dict, Tuple

import numpy as np
import imagecodecs
from napari.types import LayerData, ReaderFunction
from napari.utils.colormaps import Colormap
from napari.utils.colormaps import AVAILABLE_COLORMAPS


def load_fiji_fire_lut(lut_path):
    """Load Fiji's actual fire.lut file and convert to napari colormap."""
    try:
        print(f"Attempting to load fire.lut from: {lut_path}")
        print(f"File exists: {lut_path.exists()}")
        
        with open(lut_path, 'rb') as f:
            # Fiji LUT files are 768 bytes: 256 R values, 256 G values, 256 B values
            data = f.read(768)
            if len(data) != 768:
                raise ValueError(f"Expected 768 bytes, got {len(data)}")
            
            # Convert to numpy array
            lut_data = np.frombuffer(data, dtype=np.uint8)
            
            # Split into R, G, B channels (each 256 bytes)
            red_channel = lut_data[0:256]
            green_channel = lut_data[256:512]
            blue_channel = lut_data[512:768]
            
            # Combine into RGB array
            colors = np.column_stack([red_channel, green_channel, blue_channel])
            
            # Normalize to 0-1 range for napari
            colors = colors.astype(np.float32) / 255.0
            
            print("Successfully loaded Fiji fire LUT")
            return Colormap(colors, name='Fiji Fire')
    except Exception as e:
        print(f"Error loading Fiji fire LUT from {lut_path}: {e}")
        # Fallback to a simple fire colormap
        return create_fallback_fire_colormap()


def create_fallback_fire_colormap():
    """Create a fallback fire colormap if LUT loading fails."""
    colors = []
    for i in range(256):
        if i < 85:  # Black to Red
            red = int(255 * i / 84)
            green = 0
            blue = 0
        elif i < 171:  # Red to Yellow
            red = 255
            green = int(255 * (i - 85) / 85)
            blue = 0
        else:  # Yellow to White
            red = 255
            green = 255
            blue = int(255 * (i - 171) / 84)
        
        colors.append([red, green, blue])
    
    colors = np.array(colors, dtype=np.float32) / 255.0
    return Colormap(colors, name='Fallback Fire')


def register_fire_colormap():
    """Register the fire colormap with napari's colormap registry."""
    try:
        # Try to load the fire.lut file
        lut_path = Path(__file__).parent / 'fire.lut'
        if lut_path.exists():
            fire_colormap = load_fiji_fire_lut(lut_path)
        else:
            # Fallback to generated colormap
            fire_colormap = create_fallback_fire_colormap()
        
        # Register with napari's colormap registry
        AVAILABLE_COLORMAPS['fire'] = fire_colormap
        print("Successfully registered 'fire' colormap with napari")
        
    except Exception as e:
        print(f"Error registering fire colormap: {e}")
        # Register fallback colormap
        fire_colormap = create_fallback_fire_colormap()
        AVAILABLE_COLORMAPS['fire'] = fire_colormap
        print("Registered fallback fire colormap with napari")


def parse_cft_metadata(study_dir: Path) -> Dict[str, Any]:
    """Parse CFT metadata from JSON files in the study directory."""
    metadata = {}
    
    # Parse study details
    study_detail_path = study_dir / "study_detail.json"
    if study_detail_path.exists():
        with open(study_detail_path, 'r') as f:
            study_data = json.load(f)
            metadata['study_details'] = study_data.get('study_details', {})
            metadata['protocol_detail'] = study_data.get('protocol_detail (out)', {})
            metadata['system_details'] = study_data.get('system_details', {})
    
    # Parse calibration data
    calibration_dir = study_dir / "calibration"
    if calibration_dir.exists():
        metadata['calibration'] = {}
        
        # Filter catalog
        filter_catalog_path = calibration_dir / "filter_catalog.json"
        if filter_catalog_path.exists():
            with open(filter_catalog_path, 'r') as f:
                metadata['calibration']['filters'] = json.load(f).get('filters', [])
        
        # Laser catalog
        laser_catalog_path = calibration_dir / "laser_catalog.json"
        if laser_catalog_path.exists():
            with open(laser_catalog_path, 'r') as f:
                metadata['calibration']['lasers'] = json.load(f).get('lasers', [])
        
        # Hardware configs
        hardware_config_path = calibration_dir / "hardware_configs.json"
        if hardware_config_path.exists():
            with open(hardware_config_path, 'r') as f:
                metadata['calibration']['hardware'] = json.load(f)
    
    return metadata


def load_cft_image(file_path: Path) -> Optional[np.ndarray]:
    """Load a single CFT image file (JXL, JLS, PNG, JPG)."""
    try:
        if file_path.suffix.lower() in ['.jxl', '.jls']:
            # Use imagecodecs for JXL/JLS files
            with open(file_path, 'rb') as f:
                data = f.read()
            
            if file_path.suffix.lower() == '.jls':
                decoded_data = imagecodecs.jpegls_decode(data)
            elif file_path.suffix.lower() == '.jxl':
                decoded_data = imagecodecs.jpegxl_decode(data)
            
            if not isinstance(decoded_data, np.ndarray):
                decoded_data = np.array(decoded_data)
            
            return np.ascontiguousarray(decoded_data)
        
        elif file_path.suffix.lower() in ['.png', '.jpg', '.jpeg']:
            # Use PIL for standard image formats
            from PIL import Image
            img = Image.open(file_path)
            return np.array(img)
        
    except Exception as e:
        print(f"Error loading {file_path}: {e}")
        return None


def discover_cft_channels(study_dir: Path) -> Dict[str, List[Path]]:
    """Discover fluorescence channels and their image files."""
    channels = {}
    
    # Look for fluorescence channel directories
    for item in study_dir.iterdir():
        if item.is_dir() and item.name.startswith('ex_') and 'nm_em_' in item.name:
            channel_name = item.name
            channels[channel_name] = []
            
            # Look for exposure time subdirectories
            for exp_dir in item.iterdir():
                if exp_dir.is_dir() and exp_dir.name.isdigit():
                    # Look for image files in this exposure directory
                    for img_file in exp_dir.iterdir():
                        if img_file.suffix.lower() in ['.png', '.jpg', '.jpeg', '.jxl', '.jls']:
                            channels[channel_name].append(img_file)
    
    # Look for RGB data
    rgb_dir = study_dir / "rgb"
    if rgb_dir.exists():
        channels['rgb'] = []
        for img_file in rgb_dir.iterdir():
            if img_file.suffix.lower() in ['.png', '.jpg', '.jpeg', '.jxl', '.jls']:
                channels['rgb'].append(img_file)
    
    # Look for low-res RGB data
    lowres_rgb_dir = study_dir / "lowres" / "rgb"
    if lowres_rgb_dir.exists():
        channels['lowres_rgb'] = []
        for img_file in lowres_rgb_dir.iterdir():
            if img_file.suffix.lower() in ['.png', '.jpg', '.jpeg', '.jxl', '.jls']:
                channels['lowres_rgb'].append(img_file)
    
    return channels


def create_channel_colormap(channel_name: str) -> str:
    """Get appropriate colormap name for fluorescence channel."""
    if '640' in channel_name and '680' in channel_name:
        # Red channel - use fire colormap
        return 'fire'
    elif '780' in channel_name and '840' in channel_name:
        # NIR channel - use magenta colormap
        return 'magenta'
    else:
        # Default to grayscale
        return 'gray'


def napari_get_reader(path):
    """A Reader contribution for CFT datasets.

    Parameters
    ----------
    path : str or list of str
        Path to file, or list of paths.

    Returns
    -------
    function or None
        If the path is a recognized format, return a function that accepts the
        same path or list of paths, and returns a list of layer data tuples.
    """
    if isinstance(path, list):
        # reader plugins may be handed single path, or a list of paths.
        # if it is a list, it is assumed to be an image stack...
        # so we are only going to look at the first file.
        path = path[0]

    # Check if it's a directory
    if os.path.isdir(path):
        # Check if directory contains CFT study structure
        study_path = Path(path)
        study_detail_path = study_path / "study_detail.json"
        if study_detail_path.exists():
            return reader_function
        return None

    # Check if it's a study_detail.json file
    if path.endswith("study_detail.json"):
        return reader_function

    # Check if it's a supported image file
    supported_extensions = (".png", ".jpg", ".jpeg", ".jxl", ".jls")
    if any(path.lower().endswith(ext) for ext in supported_extensions):
        return reader_function

    return None


def reader_function(path):
    """Take a path or list of paths and return a list of LayerData tuples.

    Readers are expected to return data as a list of tuples, where each tuple
    is (data, [add_kwargs, [layer_type]]), "add_kwargs" and "layer_type" are
    both optional.

    Parameters
    ----------
    path : str or list of str
        Path to file, or list of paths.

    Returns
    -------
    layer_data : list of tuples
        A list of LayerData tuples where each tuple in the list contains
        (data, metadata, layer_type), where data is a numpy array, metadata is
        a dict of keyword arguments for the corresponding viewer.add_* method
        in napari, and layer_type is a lower-case string naming the type of
        layer. Both "meta", and "layer_type" are optional. napari will
        default to layer_type=="image" if not provided
    """
    if isinstance(path, str):
        path = [path]
    
    layer_data_list = []
    
    for study_path in path:
        study_path = Path(study_path)
        
        # If it's a study_detail.json file, get the parent directory
        if study_path.name == "study_detail.json":
            study_path = study_path.parent
        
        # If it's a single image file, load it directly
        if study_path.is_file() and study_path.suffix.lower() in ['.png', '.jpg', '.jpeg', '.jxl', '.jls']:
            img = load_cft_image(study_path)
            if img is not None:
                layer_data_list.append((img, {}, "image"))
            continue
        
        if not study_path.exists() or not study_path.is_dir():
            continue
        
        # Check if this looks like a CFT study directory
        study_detail_path = study_path / "study_detail.json"
        if not study_detail_path.exists():
            continue
        
        print(f"Loading CFT dataset: {study_path.name}")
        
        # Parse metadata
        metadata = parse_cft_metadata(study_path)
        
        # Discover channels
        channels = discover_cft_channels(study_path)
        
        # Create layers for each channel
        for channel_name, image_files in channels.items():
            if not image_files:
                continue
            
            # Load the first image to get dimensions
            first_image = load_cft_image(image_files[0])
            if first_image is None:
                continue
            
            # If multiple images, stack them
            if len(image_files) > 1:
                images = []
                for img_file in sorted(image_files):
                    img = load_cft_image(img_file)
                    if img is not None:
                        images.append(img)
                
                if images:
                    # Stack images along first dimension
                    stacked_data = np.stack(images, axis=0)
                else:
                    continue
            else:
                stacked_data = first_image
            
            # Create layer metadata
            layer_metadata = {
                'name': f"{study_path.name}_{channel_name}",
                'channel_name': channel_name,
                'study_metadata': metadata
            }
            
            # Set appropriate contrast limits
            data_min = float(np.percentile(stacked_data, 0.1))
            data_max = float(np.percentile(stacked_data, 99.9))
            layer_metadata['contrast_limits'] = [data_min, data_max]
            
            # Set colormap
            if channel_name in ['rgb', 'lowres_rgb']:
                layer_metadata['rgb'] = True
                layer_type = 'image'
            else:
                layer_metadata['colormap'] = create_channel_colormap(channel_name)
                layer_type = 'image'
            
            # Add channel-specific metadata
            if 'ex_' in channel_name and 'nm_em_' in channel_name:
                # Extract excitation and emission wavelengths
                parts = channel_name.split('_')
                if len(parts) >= 4:
                    layer_metadata['excitation_wavelength'] = parts[1].replace('nm', '')
                    layer_metadata['emission_wavelength'] = parts[3].replace('nm', '')
            
            print(f"  Created layer: {layer_metadata['name']} - shape: {stacked_data.shape}")
            
            layer_data_list.append((stacked_data, layer_metadata, layer_type))
    
    return layer_data_list
