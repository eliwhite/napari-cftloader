"""
CFT Dataset Loader Widget for napari.
"""

from pathlib import Path
from typing import List, Dict, Any, Optional
import json

import numpy as np
import napari
from qtpy.QtWidgets import (
    QWidget, QVBoxLayout, QPushButton, QLabel, 
    QFileDialog, QGroupBox, QTextEdit, QComboBox,
    QHBoxLayout, QScrollArea, QTabWidget
)
from qtpy.QtCore import Qt


class CFTDatasetLoader(QWidget):
    """CFT dataset loader widget."""
    
    def __init__(self, napari_viewer: napari.Viewer):
        super().__init__()
        self.viewer = napari_viewer
        self.current_study_path = None
        self.current_metadata = {}
        self.current_roi_path = None
        
        self.setup_ui()
        self.setup_connections()
    
    def setup_ui(self):
        """Set up the user interface."""
        layout = QVBoxLayout()
        
        # Title
        title = QLabel("CFT Dataset Loader")
        layout.addWidget(title)
        
        # File selection (always visible)
        file_group = QGroupBox("Select CFT Dataset")
        file_layout = QVBoxLayout()
        
        self.file_label = QLabel("No study selected")
        self.file_label.setStyleSheet("color: gray; font-style: italic;")
        file_layout.addWidget(self.file_label)
        
        self.open_button = QPushButton("Open CFT Dataset")
        self.open_button.setMinimumHeight(30)
        file_layout.addWidget(self.open_button)
        
        file_group.setLayout(file_layout)
        layout.addWidget(file_group)
        
        # Create tab widget
        self.tab_widget = QTabWidget()
        
        # Main tab - Load options
        self.main_tab = QWidget()
        main_layout = QVBoxLayout()
        
        # ROI selection
        roi_group = QGroupBox("Select ROI")
        roi_layout = QVBoxLayout()
        
        self.roi_combo = QComboBox()
        self.roi_combo.setEnabled(False)
        roi_layout.addWidget(self.roi_combo)
        
        roi_group.setLayout(roi_layout)
        main_layout.addWidget(roi_group)
        
        # Loader options
        loader_group = QGroupBox("Load Data")
        loader_layout = QVBoxLayout()
        
        self.load_rgb_button = QPushButton("Load RGB Stack")
        self.load_rgb_button.setEnabled(False)
        self.load_rgb_button.setMinimumHeight(30)
        loader_layout.addWidget(self.load_rgb_button)
        
        # Fluorescence channels section
        self.fluorescence_group = QGroupBox("Fluorescence Channels")
        self.fluorescence_layout = QVBoxLayout()
        self.fluorescence_group.setLayout(self.fluorescence_layout)
        loader_layout.addWidget(self.fluorescence_group)
        
        loader_group.setLayout(loader_layout)
        main_layout.addWidget(loader_group)
        
        self.main_tab.setLayout(main_layout)
        self.tab_widget.addTab(self.main_tab, "Load Data")
        
        # Details tab - Study details
        self.details_tab = QWidget()
        details_layout = QVBoxLayout()
        
        self.details_text = QTextEdit()
        self.details_text.setReadOnly(True)
        details_layout.addWidget(self.details_text)
        
        self.details_tab.setLayout(details_layout)
        self.tab_widget.addTab(self.details_tab, "Study Details")
        
        layout.addWidget(self.tab_widget)
        self.setLayout(layout)
    
    def setup_connections(self):
        """Set up signal connections."""
        self.open_button.clicked.connect(self.open_cft_dataset)
        self.load_rgb_button.clicked.connect(self.load_rgb_volume)
        self.roi_combo.currentTextChanged.connect(self.on_roi_changed)
    
    def open_cft_dataset(self):
        """Open a CFT dataset by selecting study_detail.json file."""
        file_path, _ = QFileDialog.getOpenFileName(
            self,
            "Select study_detail.json file",
            "",
            "JSON files (*.json);;All files (*)"
        )
        
        if file_path:
            self.load_study_details(file_path)
    
    def load_study_details(self, study_detail_path: str):
        """Load and display study details from study_detail.json."""
        try:
            study_path = Path(study_detail_path).parent
            self.current_study_path = str(study_path)
            
            # Load study_detail.json
            with open(study_detail_path, 'r') as f:
                study_data = json.load(f)
            
            # Update file label
            self.file_label.setText(f"Study: {study_path.name}")
            self.file_label.setStyleSheet("color: black;")
            
            # Parse and display study details
            details = []
            details.append(f"Study: {study_path.name}")
            details.append(f"Path: {study_path}")
            details.append("")
            
            # Get FOV from study_details
            fov = "N/A"
            if 'study_details' in study_data:
                study_info = study_data['study_details']
                fov = study_info.get('fov', 'N/A')
                details.append("Study Information:")
                details.append(f"  Subject: {study_info.get('subject', 'N/A')}")
                details.append(f"  Protocol: {study_info.get('protocol', 'N/A')}")
                details.append(f"  FOV: {fov}")
                details.append(f"  Slices: {study_info.get('num_slices', 'N/A')}")
                details.append(f"  Slice Thickness: {study_info.get('slice_thickness', 'N/A')} μm")
                details.append(f"  Temperature: {study_info.get('temp_setpoint', 'N/A')}°C")
                details.append("")
            
            # Note: Available channels will be shown after ROI selection
            details.append("Note: Available channels will be shown after selecting an ROI")
            details.append("")
            
            if 'protocol_detail' in study_data:
                protocol = study_data['protocol_detail'].get('protocol', {})
                if 'apps' in protocol:
                    details.append("Imaging Applications:")
                    for app in protocol['apps']:
                        details.append(f"  {app.get('name', 'Unknown')}: {app.get('laser', 'N/A')}nm laser, {app.get('filter', 'N/A')} filter")
                    details.append("")
            
            self.details_text.setPlainText("\n".join(details))
            self.current_metadata = study_data
            
            # RGB button will be enabled/disabled after ROI selection
            self.load_rgb_button.setEnabled(False)
            
            # Check for ROI folders and populate ROI dropdown
            self.populate_roi_dropdown(study_path)
            
            # Create fluorescence channel controls (will be empty initially, populated after ROI selection)
            self.create_fluorescence_controls({})
            
        except Exception as e:
            self.details_text.setPlainText(f"Error loading study details: {str(e)}")
            self.current_study_path = None
            self.load_rgb_button.setEnabled(False)
    
    def discover_channels(self, study_path: Path) -> Dict[str, List[Path]]:
        """Discover available channels in the study by scanning directories."""
        channels = {}
        
        # Check if we should look in ROI folder or direct study folder
        roi_path = self.get_current_roi_path()
        search_path = roi_path if roi_path else study_path
        
        # Look for fluorescence channel directories
        for item in search_path.iterdir():
            if item.is_dir() and item.name.startswith('ex_') and 'nm_em_' in item.name:
                channel_name = item.name
                channels[channel_name] = []
                
                # Look for exposure time subdirectories
                for exp_dir in item.iterdir():
                    if exp_dir.is_dir() and exp_dir.name.isdigit():
                        for img_file in exp_dir.iterdir():
                            if img_file.suffix.lower() in ['.png', '.jpg', '.jpeg', '.jxl', '.jls']:
                                channels[channel_name].append(img_file)
        
        # Look for RGB data
        rgb_dir = search_path / "rgb"
        if rgb_dir.exists():
            channels['rgb'] = []
            for img_file in rgb_dir.iterdir():
                if img_file.suffix.lower() in ['.png', '.jpg', '.jpeg', '.jxl', '.jls']:
                    channels['rgb'].append(img_file)
        
        # Look for low-res RGB data
        lowres_rgb_dir = search_path / "lowres" / "rgb"
        if lowres_rgb_dir.exists():
            channels['lowres_rgb'] = []
            for img_file in lowres_rgb_dir.iterdir():
                if img_file.suffix.lower() in ['.png', '.jpg', '.jpeg', '.jxl', '.jls']:
                    channels['lowres_rgb'].append(img_file)
        
        return channels
    
    def populate_roi_dropdown(self, study_path: Path):
        """Populate ROI dropdown with available ROI folders."""
        self.roi_combo.clear()
        
        # Look for ROI folder
        roi_dir = study_path / "rois"
        if roi_dir.exists() and roi_dir.is_dir():
            # Get all subdirectories in ROI folder
            roi_folders = []
            for item in roi_dir.iterdir():
                if item.is_dir():
                    roi_folders.append(item.name)
            
            if roi_folders:
                roi_folders.sort()
                self.roi_combo.addItems(roi_folders)
                self.roi_combo.setEnabled(True)
                self.current_roi_path = str(roi_dir)
            else:
                self.roi_combo.addItem("No ROI folders found")
                self.roi_combo.setEnabled(False)
                self.current_roi_path = None
        else:
            # No rois folder, look for direct channels
            self.roi_combo.addItem("No rois folder - using direct channels")
            self.roi_combo.setEnabled(False)
            self.current_roi_path = None
    
    def get_current_roi_path(self) -> Optional[Path]:
        """Get the current ROI path based on selection."""
        if not self.current_roi_path or not self.roi_combo.isEnabled():
            return None
        
        selected_roi = self.roi_combo.currentText()
        if selected_roi and selected_roi != "No ROI folders found" and selected_roi != "No ROI folder - using direct channels":
            return Path(self.current_roi_path) / selected_roi
        
        return None
    
    def on_roi_changed(self):
        """Handle ROI selection change."""
        if self.current_study_path:
            # Refresh channels based on new ROI selection
            study_path = Path(self.current_study_path)
            channels = self.discover_channels(study_path)
            self.create_fluorescence_controls(channels)
            
            # Update RGB button state
            if channels.get('rgb'):
                self.load_rgb_button.setEnabled(True)
            else:
                self.load_rgb_button.setEnabled(False)
            
            # Update study details with available channels
            self.update_study_details_with_channels(channels)
    
    def update_study_details_with_channels(self, channels: Dict[str, List[Path]]):
        """Update study details with available channels information."""
        if not self.current_study_path:
            return
        
        try:
            study_path = Path(self.current_study_path)
            
            # Get current details text
            current_text = self.details_text.toPlainText()
            
            # Find where to insert channel information
            lines = current_text.split('\n')
            new_lines = []
            
            for line in lines:
                new_lines.append(line)
                # Insert channel info after the "Note: Available channels..." line
                if "Note: Available channels will be shown after selecting an ROI" in line:
                    # Replace this line with actual channel info
                    new_lines.pop()  # Remove the note line
                    
                    if channels:
                        new_lines.append("Available Data Channels:")
                        for channel_name, files in channels.items():
                            if files:  # Only show channels that have files
                                new_lines.append(f"  {channel_name}: {len(files)} files")
                                # Show exposure times for fluorescence channels
                                if channel_name.startswith('ex_') and 'nm_em_' in channel_name:
                                    exp_times = set()
                                    for file_path in files:
                                        exp_dir = file_path.parent
                                        if exp_dir.name.isdigit():
                                            exp_times.add(exp_dir.name)
                                    if exp_times:
                                        new_lines.append(f"    Exposure times: {', '.join(sorted(exp_times))} ms")
                        new_lines.append("")
                    else:
                        new_lines.append("No data channels found in selected ROI")
                        new_lines.append("")
                    break
            
            # Update the details text
            self.details_text.setPlainText('\n'.join(new_lines))
            
        except Exception as e:
            print(f"Error updating study details: {e}")
    
    def create_fluorescence_controls(self, channels: Dict[str, List[Path]]):
        """Create controls for fluorescence channels."""
        # Clear existing controls
        for i in reversed(range(self.fluorescence_layout.count())):
            item = self.fluorescence_layout.itemAt(i)
            if item and item.widget():
                item.widget().setParent(None)
        
        # Store channel controls
        self.channel_controls = {}
        
        # Create controls for each fluorescence channel
        for channel_name, files in channels.items():
            if channel_name.startswith('ex_') and 'nm_em_' in channel_name and files:
                # Get available exposure times
                exp_times = set()
                for file_path in files:
                    exp_dir = file_path.parent
                    if exp_dir.name.isdigit():
                        exp_times.add(exp_dir.name)
                
                if exp_times:
                    # Create channel control
                    channel_widget = QWidget()
                    channel_layout = QHBoxLayout()
                    channel_widget.setLayout(channel_layout)
                    
                    # Channel label
                    label = QLabel(f"{channel_name}:")
                    label.setMinimumWidth(200)
                    channel_layout.addWidget(label)
                    
                    # Exposure time dropdown
                    exp_combo = QComboBox()
                    exp_times_sorted = sorted(exp_times, key=int)
                    exp_combo.addItems(exp_times_sorted)
                    exp_combo.setMinimumWidth(100)
                    channel_layout.addWidget(exp_combo)
                    
                    # Load button
                    load_button = QPushButton("Load")
                    load_button.clicked.connect(
                        lambda checked, ch=channel_name, combo=exp_combo: 
                        self.load_fluorescence_channel(ch, combo.currentText())
                    )
                    channel_layout.addWidget(load_button)
                    
                    # Store controls
                    self.channel_controls[channel_name] = {
                        'combo': exp_combo,
                        'button': load_button
                    }
                    
                    self.fluorescence_layout.addWidget(channel_widget)
        
        # Add stretch to push everything to the top
        self.fluorescence_layout.addStretch()
    
    def load_fluorescence_channel(self, channel_name: str, exposure_time: str):
        """Load a fluorescence channel with specific exposure time."""
        if not self.current_study_path:
            return
        
        try:
            from ._reader import load_cft_image
            
            # Use ROI path if available, otherwise study path
            roi_path = self.get_current_roi_path()
            base_path = roi_path if roi_path else Path(self.current_study_path)
            channel_dir = base_path / channel_name / exposure_time
            
            if not channel_dir.exists():
                return
            
            # Get all image files in the exposure time directory
            image_files = []
            for img_file in channel_dir.iterdir():
                if img_file.suffix.lower() in ['.png', '.jpg', '.jpeg', '.jxl', '.jls']:
                    image_files.append(img_file)
            
            if not image_files:
                return
            
            # Sort files by name
            image_files.sort(key=lambda x: x.name)
            
            # Load all images
            images = []
            for img_file in image_files:
                img = load_cft_image(img_file)
                if img is not None:
                    images.append(img)
            
            if not images:
                return
            
            # Load as 3D stack for navigation (same as RGB)
            if images:
                # Stack images along first dimension (Z-axis)
                volume = np.stack(images, axis=0)
                
                # Get slice thickness from metadata and make volume isotropic
                slice_thickness = 1.0  # Default
                if 'study_details' in self.current_metadata:
                    thickness = self.current_metadata['study_details'].get('slice_thickness')
                    if thickness is not None:
                        slice_thickness = float(thickness)
                
                # Calculate isotropic scaling for 20μm × 20μm × 20μm voxels
                # To achieve true isotropy, we need each voxel to represent the same physical distance
                # If slice_thickness is 20μm, we want each voxel in all dimensions to represent 20μm
                # This means scale should be (slice_thickness, slice_thickness, slice_thickness)
                
                # Create appropriate colormap
                colormap = self.get_channel_colormap(channel_name)
                
                # Add to napari viewer as 3D stack with isotropic scaling
                self.viewer.add_image(
                    volume,
                    name=f"{base_path.name}_{channel_name}_{exposure_time}ms",
                    colormap=colormap,
                    scale=(slice_thickness, slice_thickness, slice_thickness),  # Z, Y, X scaling for isotropy
                    contrast_limits=[0, 65535] if volume.dtype == np.uint16 else [0, 255],
                    blending='additive'  # Set additive blending as default
                )
            
        except Exception as e:
            print(f"Error loading fluorescence channel: {e}")
    
    def get_channel_colormap(self, channel_name: str) -> str:
        """Get appropriate colormap for fluorescence channel."""
        if '640' in channel_name and '680' in channel_name:
            return 'red'  # Red channel
        elif '780' in channel_name and '840' in channel_name:
            return 'magenta'  # NIR channel
        else:
            return 'gray'  # Default
    
    def load_rgb_volume(self):
        """Load RGB images as a volume stack."""
        if not self.current_study_path:
            return
        
        try:
            from ._reader import load_cft_image
            
            # Use ROI path if available, otherwise study path
            roi_path = self.get_current_roi_path()
            base_path = roi_path if roi_path else Path(self.current_study_path)
            rgb_dir = base_path / "rgb"
            
            if not rgb_dir.exists():
                return
            
            # Get all RGB image files
            rgb_files = []
            for img_file in rgb_dir.iterdir():
                if img_file.suffix.lower() in ['.png', '.jpg', '.jpeg', '.jxl', '.jls']:
                    rgb_files.append(img_file)
            
            if not rgb_files:
                return
            
            # Sort files by name to ensure proper order
            rgb_files.sort(key=lambda x: x.name)
            
            # Load all images
            images = []
            for img_file in rgb_files:
                img = load_cft_image(img_file)
                if img is not None:
                    images.append(img)
            
            if not images:
                return
            
            # Load as 3D stack for navigation
            if images:
                # Stack images along first dimension (Z-axis)
                volume = np.stack(images, axis=0)
                
                # Get slice thickness from metadata and make volume isotropic
                slice_thickness = 1.0  # Default
                if 'study_details' in self.current_metadata:
                    thickness = self.current_metadata['study_details'].get('slice_thickness')
                    if thickness is not None:
                        slice_thickness = float(thickness)
                
                # Calculate isotropic scaling for 20μm × 20μm × 20μm voxels
                # To achieve true isotropy, we need each voxel to represent the same physical distance
                # If slice_thickness is 20μm, we want each voxel in all dimensions to represent 20μm
                # This means scale should be (slice_thickness, slice_thickness, slice_thickness)
                
                # Add to napari viewer as 3D stack with isotropic scaling
                self.viewer.add_image(
                    volume,
                    name=f"{base_path.name}_RGB_Stack",
                    rgb=True,
                    scale=(slice_thickness, slice_thickness, slice_thickness),  # Z, Y, X scaling for isotropy
                    contrast_limits=[0, 255],  # RGB images are typically 0-255
                    blending='additive'  # Set additive blending as default
                )
            
        except Exception as e:
            print(f"Error loading RGB volume: {e}")


def create_cft_widget() -> CFTDatasetLoader:
    """Create and return the CFT dataset loader widget."""
    # Get the current napari viewer instance
    import napari
    viewer = napari.current_viewer()
    if viewer is None:
        raise RuntimeError("No napari viewer is currently active")
    return CFTDatasetLoader(viewer)
