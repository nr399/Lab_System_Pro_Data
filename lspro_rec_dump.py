#!/usr/bin/env python3
"""
LabSystem PRO Recording File Reader (Phase 1: Structure & Metadata Validation)

This utility reads and validates the structure of a LabSystem PRO .rec file,
extracting and displaying metadata without full waveform decoding.

Reference: LSPRO_Developer.md (v3.0)
All byte offsets, sizes, and constants follow Section 10: "Summary algorithm"
All multi-byte values are little-endian.
"""

import struct
import argparse
import json
import sys
import math
from dataclasses import dataclass, field, asdict
from enum import IntEnum
from pathlib import Path
from typing import List, Dict, Optional, Union


# ============================================================================
# Section 7.12: Packet Types
# ============================================================================
class PacketType(IntEnum):
    """Packet type constants from Section 7.12"""
    FILE_HEADER = 0x00
    TRAILER = 0x01
    SECONDARY_INDEX = 0x02
    TOC = 0x03
    MASTER_INDEX = 0x04
    CHANNEL = 0x0A
    PAGE = 0x09
    RECORDING = 0x08
    DATA = 0x0E


# ============================================================================
# Section 7.3: Recording Type
# ============================================================================
class RecordingType(IntEnum):
    """Recording type constants from Section 7.3"""
    SIM_RECORDING = 0x01
    AMP_RECORDING = 0x02


# ============================================================================
# Section 6: Primitive Data Types & Section 7: User-Defined Types
# ============================================================================

@dataclass
class Range:
    """Section 7.2: Range structure (8 bytes)
    
    Represents a time range in milliseconds or sequence range.
    - Duration = End - Begin
    - Inclusive of Begin, exclusive of End
    """
    Begin: int  # INT32 at offset 0
    End: int    # INT32 at offset 4

    @classmethod
    def from_bytes(cls, data: bytes, offset: int = 0):
        """Read Range from byte buffer at given offset"""
        begin, end = struct.unpack_from('<ii', data, offset)
        return cls(Begin=begin, End=end)
    
    def overlaps(self, other: 'Range') -> bool:
        """Check if this range overlaps with another"""
        return self.Begin < other.End and other.Begin < self.End


@dataclass
class PacketHeader:
    """Section 8.1: Generic PacketHeader (8 bytes)
    
    All packets except FileHeader are wrapped in this header.
    """
    PacketType: int  # INT32 at offset 0
    PacketSize: int  # INT32 at offset 4

    @classmethod
    def from_bytes(cls, data: bytes, offset: int = 0):
        """Read PacketHeader from byte buffer"""
        packet_type, packet_size = struct.unpack_from('<ii', data, offset)
        return cls(PacketType=packet_type, PacketSize=packet_size)
    
    @staticmethod
    def SIZE():
        return 8


@dataclass
class FileHeader:
    """Section 9.1: FileHeader (16 bytes)
    
    Always located at file offset 0.
    Format v3.0 validation:
    - Version[4] == 0x03
    - Version[5] == 0x5045
    """
    Version: List[int] = field(default_factory=list)  # INT16[8]

    @classmethod
    def from_bytes(cls, data: bytes):
        """Read FileHeader from beginning of file"""
        version = list(struct.unpack('<8h', data[:16]))
        return cls(Version=version)
    
    def is_valid_v3(self) -> bool:
        """Validate format version 3.0"""
        return len(self.Version) >= 6 and self.Version[4] == 0x03 and self.Version[5] == 0x5045


@dataclass
class Trailer:
    """Section 9.9: Trailer (12 bytes)
    
    Located at FileLength - (sizeof(PacketHeader) + sizeof(Trailer))
    = FileLength - 20
    """
    R: Range              # Range at offset 0 (8 bytes)
    TocOffset: int        # UINT32 at offset 8

    @classmethod
    def from_bytes(cls, data: bytes, offset: int = 0):
        """Read Trailer from byte buffer"""
        r = Range.from_bytes(data, offset)
        toc_offset, = struct.unpack_from('<I', data, offset + 8)
        return cls(R=r, TocOffset=toc_offset)
    
    @staticmethod
    def SIZE():
        return 12


@dataclass
class TocElement:
    """Section 9.8.1: TocElement (8 bytes)"""
    Type: int       # UINT32 at offset 0
    Offset: int     # UINT32 at offset 4

    @classmethod
    def from_bytes(cls, data: bytes, offset: int = 0):
        """Read TocElement from byte buffer"""
        typ, off = struct.unpack_from('<II', data, offset)
        return cls(Type=typ, Offset=off)
    
    @staticmethod
    def SIZE():
        return 8


@dataclass
class TOC:
    """Section 9.8: Table of Contents
    
    Located at Trailer.TocOffset
    """
    NumElements: int
    Elements: List[TocElement] = field(default_factory=list)

    @classmethod
    def from_bytes(cls, data: bytes, offset: int = 0):
        """Read TOC from byte buffer"""
        num_elements, = struct.unpack_from('<I', data, offset)
        elements = []
        elem_offset = offset + 4
        for i in range(num_elements):
            elem = TocElement.from_bytes(data, elem_offset)
            elements.append(elem)
            elem_offset += TocElement.SIZE()
        return cls(NumElements=num_elements, Elements=elements)


@dataclass
class IndexElement:
    """Section 9.7.1: IndexElement (12 bytes)
    
    Maps a Range to a file offset.
    """
    R: Range        # Range at offset 0 (8 bytes)
    Offset: int     # UINT32 at offset 8

    @classmethod
    def from_bytes(cls, data: bytes, offset: int = 0):
        """Read IndexElement from byte buffer"""
        r = Range.from_bytes(data, offset)
        off, = struct.unpack_from('<I', data, offset + 8)
        return cls(R=r, Offset=off)
    
    @staticmethod
    def SIZE():
        return 12


@dataclass
class Index:
    """Section 9.7: Index (Master or Secondary)
    
    Maps Ranges to file offsets for Recording, Page, Channel, Data packets.
    """
    Type: int
    NumElements: int
    Elements: List[IndexElement] = field(default_factory=list)

    @classmethod
    def from_bytes(cls, data: bytes, offset: int = 0):
        """Read Index from byte buffer"""
        typ, num_elements = struct.unpack_from('<ii', data, offset)
        elements = []
        elem_offset = offset + 8
        for i in range(num_elements):
            elem = IndexElement.from_bytes(data, elem_offset)
            elements.append(elem)
            elem_offset += IndexElement.SIZE()
        return cls(Type=typ, NumElements=num_elements, Elements=elements)


@dataclass
class Recording:
    """Section 9.2: Recording (32 bytes)
    
    Use the LAST Recording entry as the active configuration.
    """
    NumBytes: int         # UINT32 at offset 0
    RecID: int            # INT32 at offset 4
    Time: int             # FILETIME at offset 8 (stored as INT64)
    Type: int             # INT32 at offset 16
    SampleRate: int       # INT32 at offset 20
    ChannelCount: int     # INT32 at offset 24
    PageCount: int        # INT32 at offset 28

    @classmethod
    def from_bytes(cls, data: bytes, offset: int = 0):
        """Read Recording from byte buffer"""
        num_bytes, rec_id = struct.unpack_from('<Ii', data, offset)
        # FILETIME is two DWORD values forming a 64-bit value
        time_low, time_high = struct.unpack_from('<II', data, offset + 8)
        time = (time_high << 32) | time_low
        typ, sample_rate, channel_count, page_count = struct.unpack_from('<iiii', data, offset + 16)
        return cls(
            NumBytes=num_bytes,
            RecID=rec_id,
            Time=time,
            Type=typ,
            SampleRate=sample_rate,
            ChannelCount=channel_count,
            PageCount=page_count
        )


@dataclass
class Page:
    """Section 9.3: Page (variable size)
    
    Contains page name and references to channel display info.
    """
    NumBytes: int
    Reserved: int
    ScrollRate: int
    NumChannels: int
    OffsetChannelDispInfo: int
    NameLength: int
    PageName: str = ""

    @classmethod
    def from_bytes(cls, data: bytes, offset: int = 0):
        """Read Page from byte buffer"""
        num_bytes, reserved, scroll_rate, num_channels = struct.unpack_from('<iiii', data, offset)
        offset_disp, name_length = struct.unpack_from('<ii', data, offset + 16)
        
        # Read PageName as null-terminated WCHAR string
        name_offset = offset + 24
        # Each WCHAR is 2 bytes (UTF-16LE)
        name_bytes = data[name_offset:name_offset + name_length * 2]
        page_name = name_bytes.decode('utf-16le').rstrip('\x00')
        
        return cls(
            NumBytes=num_bytes,
            Reserved=reserved,
            ScrollRate=scroll_rate,
            NumChannels=num_channels,
            OffsetChannelDispInfo=offset_disp,
            NameLength=name_length,
            PageName=page_name
        )


@dataclass
class ChannelDisplayInfo:
    """Section 9.4: ChannelDisplayInfo (56 bytes)
    
    Display properties for a channel on a page.
    """
    ChannelIndex: int
    Color: int          # 0x00bbggrr
    Scale: int
    YPosition: float
    PressureFlag: int
    MinBPRange: int
    MaxBPRange: int
    BPRulerHeight: int
    BPOffset: int
    Clip: int

    @classmethod
    def from_bytes(cls, data: bytes, offset: int = 0):
        """Read ChannelDisplayInfo from byte buffer"""
        channel_index, color, scale = struct.unpack_from('<IIi', data, offset)
        # Skip 4 bytes of padding at offset 12
        y_position, = struct.unpack_from('<d', data, offset + 16)
        pressure_flag, = struct.unpack_from('<B', data, offset + 24)
        # Skip 3 bytes reserved at offset 25
        min_bp, max_bp, bp_ruler_height, bp_offset = struct.unpack_from('<iiii', data, offset + 28)
        clip, = struct.unpack_from('<h', data, offset + 44)
        
        return cls(
            ChannelIndex=channel_index,
            Color=color,
            Scale=scale,
            YPosition=y_position,
            PressureFlag=pressure_flag,
            MinBPRange=min_bp,
            MaxBPRange=max_bp,
            BPRulerHeight=bp_ruler_height,
            BPOffset=bp_offset,
            Clip=clip
        )
    
    @staticmethod
    def SIZE():
        return 56


@dataclass
class Channel:
    """Section 9.5: Channel (variable size)
    
    Channel properties including name, type, and type-specific attributes.
    """
    NumBytes: int
    Reserved1: int
    DataOffset: int
    ChannelIndex: int
    ChannelType: int
    Flags: int
    NameLength: int
    Reserved2: int
    Properties: Dict = field(default_factory=dict)  # Union based on ChannelType
    ChannelName: str = ""

    @classmethod
    def from_bytes(cls, data: bytes, offset: int = 0):
        """Read Channel from byte buffer"""
        num_bytes, reserved1, data_offset, channel_index = struct.unpack_from('<iiii', data, offset)
        channel_type, flags, name_length, reserved2 = struct.unpack_from('<IIii', data, offset + 16)
        
        # Read channel properties based on type (Section 9.5.1)
        # Properties start at offset 32
        properties, properties_size = cls._read_properties(data, offset + 32, channel_type)
        
        # Channel name: Variable-length WCHAR array after properties
        # Section 9.5: ChannelName starts after CHANNEL_PROPERTIES
        # The documentation says "WCHAR (10)" at offset 32+properties_size, but we need to
        # read the actual bytes based on what's in the structure
        name_start = offset + 32 + properties_size
        
        # The structure can have variable trailing Reserved bytes
        # Calculate max name bytes: from name_start to end of the structure
        max_name_end = offset + num_bytes
        max_name_bytes = max_name_end - name_start
        
        # Read the name buffer
        name_buffer_end = min(name_start + max_name_bytes, len(data))
        name_bytes = data[name_start:name_buffer_end]
        
        # Decode the name - look for null terminator
        # Channel name is stored as NameLength WCHARs (each WCHAR = 2 bytes, UTF-16LE)
        # The name starts at name_start and is exactly NameLength * 2 bytes
        channel_name = ""
        if name_length > 0:
            try:
                # Read exactly NameLength WCHARs (NameLength * 2 bytes)
                name_byte_len = name_length * 2
                if name_start + name_byte_len <= len(data):
                    name_bytes = data[name_start:name_start + name_byte_len]
                    channel_name = name_bytes.decode('utf-16le', errors='ignore').rstrip('\x00')
            except Exception:
                channel_name = ""
        
        return cls(
            NumBytes=num_bytes,
            Reserved1=reserved1,
            DataOffset=data_offset,
            ChannelIndex=channel_index,
            ChannelType=channel_type,
            Flags=flags,
            NameLength=name_length,
            Reserved2=reserved2,
            Properties=properties,
            ChannelName=channel_name
        )
    
    @staticmethod
    def _read_properties(data: bytes, offset: int, channel_type: int) -> tuple[Dict, int]:
        """Read CHANNEL_PROPERTIES union based on ChannelType
        
        Section 9.5.1: Different structures based on channel type
        
        Returns: (properties_dict, size_in_bytes)
        """
        props = {}
        
        # IC_ATTRIB (Section 9.5.1.1): 20 bytes
        if channel_type in [0x01, 0x03, 0x91]:  # IC, AIC, or AMP IC
            gain, high_freq, low_freq = struct.unpack_from('<III', data, offset)
            pos_elec, neg_elec = struct.unpack_from('<II', data, offset + 12)
            props.update({
                'Gain': gain,
                'HighFreq': high_freq,
                'LowFreq': low_freq,
                'PosElectrode': pos_elec,
                'NegElectrode': neg_elec
            })
            return props, 20
        
        # ECG_ATTRIB (Section 9.5.1.2): 20 bytes
        elif channel_type in [0x02, 0x04, 0x06, 0x92]:  # ECG, ECG_PLUS, VLEAD, AMP ECG
            gain, high_freq, low_freq, notch = struct.unpack_from('<IIII', data, offset)
            props.update({
                'Gain': gain,
                'HighFreq': high_freq,
                'LowFreq': low_freq,
                'Notch': notch
            })
            return props, 20
        
        # ECG_BP_ATTRIB (Section 9.5.1.3): 32 bytes
        elif channel_type in [0x82, 0x84, 0x86]:  # ECG_BP, ECG_PLUS_BP, VLEAD_BP
            gain, high_freq = struct.unpack_from('<II', data, offset)
            props.update({
                'Gain': gain,
                'HighFreq': high_freq
            })
            return props, 32
        
        # HLII_ATTRIB (Section 9.5.1.4): 8 bytes
        elif channel_type == 0x05:  # HLII
            gain, high_freq = struct.unpack_from('<II', data, offset)
            props.update({
                'Gain': gain,
                'HighFreq': high_freq
            })
            return props, 8
        
        # AMP_ATTRIB (Section 9.5.1.5): 24 bytes - for AMP recording channels
        elif channel_type in [0x94, 0x95, 0x96]:  # BP, STIM channels
            # Read AMP-specific structure
            neg_elec, pos_elec = struct.unpack_from('<HH', data, offset)
            low_freq, high_freq, notch, gain_byte = struct.unpack_from('<BBBB', data, offset + 4)
            props.update({
                'NegElectrode': neg_elec,
                'PosElectrode': pos_elec,
                'LowFreq': low_freq,
                'HighFreq': high_freq,
                'Notch': notch,
                'Gain': gain_byte
            })
            return props, 24
        
        # Default: assume 20 bytes (most common)
        else:
            gain, = struct.unpack_from('<I', data, offset)
            props['Gain'] = gain
            return props, 20


# ============================================================================
# Main Reader Class
# ============================================================================

class LSProRecordingReader:
    """LabSystem PRO Recording File Reader
    
    Implements the algorithm from Section 10.2: Summary Algorithm
    """
    
    def __init__(self, filepath: Path, verbose: bool = False):
        self.filepath = filepath
        self.verbose = verbose
        self.file_data: bytes = None
        self.file_size: int = 0
        
        # Metadata structures
        self.file_header: Optional[FileHeader] = None
        self.trailer: Optional[Trailer] = None
        self.toc: Optional[TOC] = None
        self.recording: Optional[Recording] = None
        self.pages: List[Page] = []
        self.channels: Dict[int, Channel] = {}  # Keyed by ChannelIndex
        self.channel_display_info: List[ChannelDisplayInfo] = []
        
        # Index structures
        self.toc_map: Dict[int, int] = {}  # PacketType -> Master Index Offset
        self.recording_indices: List[IndexElement] = []
        self.page_indices: List[IndexElement] = []
        self.channel_indices: List[IndexElement] = []
        self.data_indices: List[IndexElement] = []

        # Cached decoded data for quick waveform previews
        self._decoded_cache: Dict[int, Dict] = {}
    
    def log(self, message: str):
        """Print verbose logging"""
        if self.verbose:
            print(f"[INFO] {message}")
    
    def read_file(self):
        """Step 1: Open and read entire file into memory"""
        self.log(f"Reading file: {self.filepath}")
        with open(self.filepath, 'rb') as f:
            self.file_data = f.read()
        self.file_size = len(self.file_data)
        self.log(f"File size: {self.file_size} bytes")
    
    def validate_file_header(self):
        """Step 2: Read and validate FileHeader (Section 9.1)
        
        FileHeader is always at offset 0.
        Validate format version 3.0:
        - Version[4] == 0x03
        - Version[5] == 0x5045
        """
        self.log("Reading FileHeader at offset 0")
        self.file_header = FileHeader.from_bytes(self.file_data)
        
        if not self.file_header.is_valid_v3():
            raise ValueError(
                f"Invalid or unsupported file format version. "
                f"Expected Version[4]=0x03, Version[5]=0x5045, "
                f"got Version[4]={hex(self.file_header.Version[4])}, "
                f"Version[5]={hex(self.file_header.Version[5])}"
            )
        
        self.log(f"FileHeader validated: Format v3.0")
    
    def read_trailer(self):
        """Step 3: Locate and read Trailer (Section 9.9)
        
        Trailer is at: FileLength - (sizeof(PacketHeader) + sizeof(Trailer))
                     = FileLength - 20
        """
        trailer_offset = self.file_size - (PacketHeader.SIZE() + Trailer.SIZE())
        self.log(f"Reading Trailer at offset {trailer_offset}")
        
        # Read PacketHeader
        header = PacketHeader.from_bytes(self.file_data, trailer_offset)
        if header.PacketType != PacketType.TRAILER:
            raise ValueError(
                f"Expected Trailer packet (0x01) at offset {trailer_offset}, "
                f"got {hex(header.PacketType)}"
            )
        
        # Read Trailer payload
        self.trailer = Trailer.from_bytes(
            self.file_data,
            trailer_offset + PacketHeader.SIZE()
        )
        
        self.log(f"Trailer: Range=[{self.trailer.R.Begin}, {self.trailer.R.End}), "
                f"TocOffset={self.trailer.TocOffset}")
    
    def read_toc(self):
        """Step 4: Read Table of Contents (Section 9.8)
        
        TOC is at Trailer.TocOffset
        """
        toc_offset = self.trailer.TocOffset
        self.log(f"Reading TOC at offset {toc_offset}")
        
        # Read PacketHeader
        header = PacketHeader.from_bytes(self.file_data, toc_offset)
        if header.PacketType != PacketType.TOC:
            raise ValueError(
                f"Expected TOC packet (0x03) at offset {toc_offset}, "
                f"got {hex(header.PacketType)}"
            )
        
        # Read TOC payload
        self.toc = TOC.from_bytes(self.file_data, toc_offset + PacketHeader.SIZE())
        
        # Build TOC map: PacketType -> Master Index Offset
        for elem in self.toc.Elements:
            self.toc_map[elem.Type] = elem.Offset
            self.log(f"  TOC entry: Type={hex(elem.Type)}, MasterIndexOffset={elem.Offset}")
    
    def read_master_and_secondary_indices(self, packet_type: PacketType) -> List[IndexElement]:
        """Step 5: Read Master and Secondary Indices for a packet type
        
        Section 10.1: For each packet type, read Master Index, then follow
        to Secondary Indices.
        
        Returns: List of all Secondary IndexElements
        """
        if packet_type not in self.toc_map:
            self.log(f"No Master Index for packet type {hex(packet_type)}")
            return []
        
        master_offset = self.toc_map[packet_type]
        self.log(f"Reading Master Index for type {hex(packet_type)} at offset {master_offset}")
        
        # Read Master Index PacketHeader
        header = PacketHeader.from_bytes(self.file_data, master_offset)
        if header.PacketType != PacketType.MASTER_INDEX:
            raise ValueError(
                f"Expected Master Index (0x04) at {master_offset}, "
                f"got {hex(header.PacketType)}"
            )
        
        # Read Master Index
        master_index = Index.from_bytes(self.file_data, master_offset + PacketHeader.SIZE())
        self.log(f"  Master Index: Type={hex(master_index.Type)}, "
                f"NumElements={master_index.NumElements}")
        
        # Read all Secondary Indices referenced by Master Index
        all_secondary_elements = []
        for master_elem in master_index.Elements:
            sec_offset = master_elem.Offset
            self.log(f"    Reading Secondary Index at offset {sec_offset}")
            
            # Read Secondary Index PacketHeader
            sec_header = PacketHeader.from_bytes(self.file_data, sec_offset)
            if sec_header.PacketType != PacketType.SECONDARY_INDEX:
                raise ValueError(
                    f"Expected Secondary Index (0x02) at {sec_offset}, "
                    f"got {hex(sec_header.PacketType)}"
                )
            
            # Read Secondary Index
            sec_index = Index.from_bytes(self.file_data, sec_offset + PacketHeader.SIZE())
            all_secondary_elements.extend(sec_index.Elements)
            self.log(f"      Secondary Index: NumElements={sec_index.NumElements}")
        
        return all_secondary_elements
    
    def read_recording_metadata(self):
        """Step 6: Read Recording metadata (Section 9.2)
        
        Use the LAST Recording entry as the active configuration.
        """
        self.log("Reading Recording indices")
        self.recording_indices = self.read_master_and_secondary_indices(PacketType.RECORDING)
        
        if not self.recording_indices:
            raise ValueError("No Recording indices found")
        
        # Read all Recording packets and use the last one
        recordings = []
        for idx_elem in self.recording_indices:
            offset = idx_elem.Offset
            # Read PacketHeader
            header = PacketHeader.from_bytes(self.file_data, offset)
            if header.PacketType != PacketType.RECORDING:
                self.log(f"Warning: Expected Recording packet at {offset}, got {hex(header.PacketType)}")
                continue
            
            # Read Recording
            rec = Recording.from_bytes(self.file_data, offset + PacketHeader.SIZE())
            recordings.append(rec)
        
        if not recordings:
            raise ValueError("No valid Recording packets found")
        
        # Use last Recording
        self.recording = recordings[-1]
        self.log(f"Active Recording: RecID={self.recording.RecID}, "
                f"Type={hex(self.recording.Type)}, "
                f"SampleRate={self.recording.SampleRate}, "
                f"ChannelCount={self.recording.ChannelCount}, "
                f"PageCount={self.recording.PageCount}")
    
    def read_page_metadata(self):
        """Step 7: Read Page metadata (Section 9.3)"""
        self.log("Reading Page indices")
        self.page_indices = self.read_master_and_secondary_indices(PacketType.PAGE)
        
        # Read all Page packets
        for idx_elem in self.page_indices:
            offset = idx_elem.Offset
            # Read PacketHeader
            header = PacketHeader.from_bytes(self.file_data, offset)
            if header.PacketType != PacketType.PAGE:
                self.log(f"Warning: Expected Page packet at {offset}, got {hex(header.PacketType)}")
                continue
            
            # Read Page
            page = Page.from_bytes(self.file_data, offset + PacketHeader.SIZE())
            self.pages.append(page)
            self.log(f"  Page: '{page.PageName}', ScrollRate={hex(page.ScrollRate)}, "
                    f"NumChannels={page.NumChannels}")
            
            # Read ChannelDisplayInfo array (Section 9.4)
            disp_offset = offset + PacketHeader.SIZE() + page.OffsetChannelDispInfo
            for i in range(page.NumChannels):
                disp = ChannelDisplayInfo.from_bytes(
                    self.file_data,
                    disp_offset + i * ChannelDisplayInfo.SIZE()
                )
                self.channel_display_info.append(disp)
                self.log(f"    ChannelDisplayInfo: ChannelIndex={disp.ChannelIndex}, "
                        f"Scale={disp.Scale}, Color={hex(disp.Color)}")
    
    def read_channel_metadata(self):
        """Step 8: Read Channel metadata (Section 9.5)"""
        self.log("Reading Channel indices")
        self.channel_indices = self.read_master_and_secondary_indices(PacketType.CHANNEL)
        
        # Read all Channel packets
        for idx_elem in self.channel_indices:
            offset = idx_elem.Offset
            # Read PacketHeader
            header = PacketHeader.from_bytes(self.file_data, offset)
            if header.PacketType != PacketType.CHANNEL:
                self.log(f"Warning: Expected Channel packet at {offset}, got {hex(header.PacketType)}")
                continue
            
            # Read Channel
            channel = Channel.from_bytes(self.file_data, offset + PacketHeader.SIZE())
            self.channels[channel.ChannelIndex] = channel
            if self.verbose and channel.ChannelIndex <= 50:
                self.log(f"  Channel {channel.ChannelIndex}: Name='{channel.ChannelName}' (NameLength={channel.NameLength}, NumBytes={channel.NumBytes})")
    
    def read_data_indices(self):
        """Step 9: Read Data indices (Section 9.6)
        
        Don't decode data yet, just collect the indices.
        """
        self.log("Reading Data indices")
        self.data_indices = self.read_master_and_secondary_indices(PacketType.DATA)
        self.log(f"  Found {len(self.data_indices)} Data index elements")

    # ------------------------------------------------------------------
    # Data decoding helpers
    # ------------------------------------------------------------------
    @staticmethod
    def _decode16(encoded: bytes, n_channels: int, n_samples: int) -> List[int]:
        """Decode 16-bit arithmetic-difference encoded samples into INT16 list."""
        dest = [0] * (n_channels * n_samples)
        mv = memoryview(encoded)
        idx_words = mv.cast('h')  # INT16 index nibbles
        p_index = 0  # offset into idx_words

        for ch in range(n_channels):
            shift = 0
            dst_pos = ch
            code_offset = 2 * (p_index + (n_samples >> 2))
            p_code = code_offset

            prev_sample, = struct.unpack_from('<h', mv, p_code)
            p_code += 2

            for _ in range(n_samples):
                delta = (idx_words[p_index] & (0xF << shift)) >> shift

                if delta == 8:
                    delta = struct.unpack_from('<b', mv, p_code)[0]
                    p_code += 1
                    if delta == 0:
                        curr_sample, = struct.unpack_from('<h', mv, p_code)
                        p_code += 2
                    else:
                        curr_sample = prev_sample - delta
                else:
                    if delta & 8:
                        curr_sample = prev_sample - (delta | 0xFFFFFFF0)
                    else:
                        curr_sample = prev_sample - delta

                dest[dst_pos] = curr_sample
                dst_pos += n_channels

                shift += 4
                if shift > 12:
                    shift = 0
                    p_index += 1

                prev_sample = curr_sample

            p_index = p_code // 2  # move to start of next channel block

        return dest

    @staticmethod
    def _decode12(encoded: bytes, n_channels: int, n_samples: int) -> List[int]:
        """Decode 12-bit arithmetic-difference encoded samples into INT16 list."""
        dest = [0] * (n_channels * n_samples)
        mv = memoryview(encoded)
        idx_words = mv.cast('H')  # UINT16 index nibbles
        p_index = 0

        for ch in range(n_channels):
            shift = 0
            dst_pos = ch
            code_offset = 2 * (p_index + (n_samples >> 2))
            p_code = code_offset

            prev_sample, = struct.unpack_from('<h', mv, p_code)
            p_code += 2

            for _ in range(n_samples):
                delta = (idx_words[p_index] & (0xF << shift)) >> shift

                if delta == 8:
                    delta = struct.unpack_from('<b', mv, p_code)[0]
                    p_code += 1
                    if delta == 0:
                        curr_sample, = struct.unpack_from('<h', mv, p_code)
                        p_code += 2
                    else:
                        curr_sample = prev_sample - delta
                else:
                    if delta & 8:
                        curr_sample = prev_sample - (delta | 0xFFFFFFF0)
                    else:
                        curr_sample = prev_sample - delta

                dest[dst_pos] = (curr_sample << 4)
                dst_pos += n_channels

                shift += 4
                if shift > 12:
                    shift = 0
                    p_index += 1

                prev_sample = curr_sample

            p_index = p_code // 2

        return dest

    @classmethod
    def _decode_samples(cls, comp_type: int, encoded: bytes, n_channels: int, n_samples: int) -> List[int]:
        """Dispatch to the appropriate decoder based on CompType."""
        if comp_type == 0x04:
            return cls._decode16(encoded, n_channels, n_samples)
        if comp_type == 0x07:
            return cls._decode12(encoded, n_channels, n_samples)
        raise ValueError(f"Unsupported CompType for Data packet: {hex(comp_type)}")

    def decode_data_packet(self, offset: int) -> Dict:
        """Decode a Data packet at the given file offset."""
        header = PacketHeader.from_bytes(self.file_data, offset)
        if header.PacketType != PacketType.DATA:
            raise ValueError(f"Expected Data packet at offset {offset}, found {hex(header.PacketType)}")

        data_offset = offset + PacketHeader.SIZE()
        num_channels, num_samples, comp_type, num_sample_bytes = struct.unpack_from('<iiii', self.file_data, data_offset)
        samples_start = data_offset + 16
        encoded = self.file_data[samples_start:samples_start + num_sample_bytes]
        if len(encoded) < num_sample_bytes:
            raise ValueError(
                f"Data packet at offset {offset} truncated: expected {num_sample_bytes} bytes, "
                f"got {len(encoded)}"
            )

        decoded = self._decode_samples(comp_type, encoded, num_channels, num_samples)
        return {
            'num_channels': num_channels,
            'num_samples': num_samples,
            'comp_type': comp_type,
            'num_sample_bytes': num_sample_bytes,
            'samples': decoded
        }

    def _decode_data_packet_cached(self, idx_elem: IndexElement) -> Dict:
        """Decode and cache a Data packet pointed to by an index element."""
        pkt_offset = idx_elem.Offset
        if pkt_offset not in self._decoded_cache:
            self._decoded_cache[pkt_offset] = self.decode_data_packet(pkt_offset)
        return self._decoded_cache[pkt_offset]

    def get_data_indices_for_range(self, start_ms: int, duration_ms: int) -> List[IndexElement]:
        """Return Data index elements overlapping [start_ms, start_ms+duration_ms)."""
        end_ms = start_ms + duration_ms
        target = Range(Begin=start_ms, End=end_ms)
        hits = [idx for idx in self.data_indices if idx.R.overlaps(target)]
        return sorted(hits, key=lambda e: e.R.Begin)

    def decode_window(self, channel_indices: List[int], start_ms: int, duration_ms: int) -> Dict[int, List[int]]:
        """Decode a time window across multiple Data packets for selected channels."""
        if not self.data_indices:
            raise ValueError("No Data indices available to decode waveforms")

        sample_rate = self.recording.SampleRate
        window = {ch: [] for ch in channel_indices}
        hits = self.get_data_indices_for_range(start_ms, duration_ms)
        if not hits:
            # If no packet overlaps, pick the nearest by Begin
            nearest = min(self.data_indices, key=lambda e: abs(e.R.Begin - start_ms))
            hits = [nearest]
            start_ms = nearest.R.Begin

        end_ms = start_ms + duration_ms
        for idx_elem in hits:
            packet = self._decode_data_packet_cached(idx_elem)
            n_channels = packet['num_channels']
            n_samples = packet['num_samples']
            samples = packet['samples']

            pkt_begin = idx_elem.R.Begin
            pkt_end = idx_elem.R.End
            pkt_duration = pkt_end - pkt_begin
            if pkt_duration <= 0:
                continue

            # Map window boundaries into packet sample indices
            rel_start_ms = max(start_ms, pkt_begin) - pkt_begin
            rel_end_ms = min(end_ms, pkt_end) - pkt_begin
            start_idx = int(rel_start_ms * sample_rate / 1000)
            end_idx = min(n_samples, math.ceil(rel_end_ms * sample_rate / 1000))
            if end_idx <= start_idx:
                continue

            for ch_idx in channel_indices:
                channel = self.channels.get(ch_idx)
                if not channel:
                    continue
                slot = channel.DataOffset if 0 <= channel.DataOffset < n_channels else ch_idx % n_channels
                chan_samples = samples[slot::n_channels]
                window[ch_idx].extend(chan_samples[start_idx:end_idx])

        return window

    def build_12lead_preview(self, start_ms: int, duration_ms: int) -> Dict[str, List[int]]:
        """Assemble a 12-lead window using display order or ECG types."""
        channel_indices = self.get_12lead_channels()
        if not channel_indices:
            raise ValueError("No 12-lead channels detected")

        waveforms = self.decode_window(channel_indices, start_ms, duration_ms)
        lead_order = [
            "I", "II", "III",
            "AVR", "AVL", "AVF",
            "V1", "V2", "V3",
            "V4", "V5", "V6"
        ]

        leads: Dict[str, List[int]] = {}
        used = set()

        for ch_idx in channel_indices:
            channel = self.channels.get(ch_idx)
            data = waveforms.get(ch_idx, [])
            label = None
            norm = self._normalize_lead_name(channel.ChannelName if channel else "")
            for candidate in lead_order:
                cand_norm = candidate.upper()
                if norm in (cand_norm, f"LEAD{cand_norm}", f"L{cand_norm}"):
                    label = candidate
                    break

            if not label:
                for candidate in lead_order:
                    if candidate not in used:
                        label = candidate
                        break

            if label:
                leads[label] = data
                used.add(label)

        return leads

    def get_12lead_channels(self) -> List[int]:
        """Attempt to find 12-lead ECG channel indices using page name or ECG types."""
        # Prefer an explicit 12-lead page name
        page_indices = [i for i, p in enumerate(self.pages) if '12' in p.PageName.lower() and 'lead' in p.PageName.lower()]
        if page_indices:
            disp_list = self.get_page_channels(page_indices[0])
            return [d.ChannelIndex for d in disp_list]

        # Fallback: use ECG-like channel types
        ecg_types = {0x02, 0x04, 0x06, 0x92}
        ecg_channels = [ch_idx for ch_idx, ch in self.channels.items() if ch.ChannelType in ecg_types]
        return sorted(ecg_channels)[:12]

    @staticmethod
    def _normalize_lead_name(name: str) -> str:
        return name.upper().replace(' ', '').replace('-', '') if name else ''

    def plot_12lead_grid(self, leads: Dict[str, List[int]], sample_rate: int, out_path: Path, title: str):
        """Plot a 12-lead style grid to PNG."""
        try:
            import matplotlib.pyplot as plt
        except ImportError:
            raise ImportError("matplotlib is required for plotting. Install with pip install matplotlib")

        lead_order = [
            "I", "II", "III",
            "AVR", "AVL", "AVF",
            "V1", "V2", "V3",
            "V4", "V5", "V6"
        ]

        fig, axes = plt.subplots(4, 3, figsize=(12, 8), sharex=True)
        t_axes = axes.flatten()
        for idx, lead_name in enumerate(lead_order):
            ax = t_axes[idx]
            data = leads.get(lead_name)
            if not data:
                ax.set_title(f"{lead_name} (missing)")
                ax.axis('off')
                continue
            times = [i / sample_rate for i in range(len(data))]
            ax.plot(times, data, linewidth=0.6)
            ax.set_title(lead_name)
            ax.grid(True, linestyle='--', linewidth=0.3)
        fig.suptitle(title)
        fig.tight_layout()
        out_path.parent.mkdir(parents=True, exist_ok=True)
        fig.savefig(out_path)
        plt.close(fig)

    def get_page_channels(self, page_index: int) -> List[ChannelDisplayInfo]:
        """Return ChannelDisplayInfo entries for a page index (0-based)."""
        if page_index < 0 or page_index >= len(self.pages):
            return []
        start = 0
        for idx in range(page_index):
            start += self.pages[idx].NumChannels
        end = start + self.pages[page_index].NumChannels
        return self.channel_display_info[start:end]

    def extract_waveform(self, channel_index: int, max_samples: int = 2000) -> Dict:
        """Decode the first Data packet and return waveform for the given channel."""
        if not self.data_indices:
            raise ValueError("No Data indices available to decode waveforms")

        # Pick earliest Data packet
        first_idx = sorted(self.data_indices, key=lambda e: e.R.Begin)[0]
        pkt_offset = first_idx.Offset

        if pkt_offset in self._decoded_cache:
            packet = self._decoded_cache[pkt_offset]
        else:
            packet = self.decode_data_packet(pkt_offset)
            self._decoded_cache[pkt_offset] = packet

        n_channels = packet['num_channels']
        n_samples = packet['num_samples']
        samples = packet['samples']

        channel = self.channels.get(channel_index)
        if not channel:
            raise ValueError(f"ChannelIndex {channel_index} not found")

        # DataOffset is the interleaving slot
        slot = channel.DataOffset if 0 <= channel.DataOffset < n_channels else channel_index % n_channels
        waveform = samples[slot::n_channels]
        if max_samples:
            waveform = waveform[:max_samples]

        return {
            'waveform': waveform,
            'packet_offset': pkt_offset,
            'range_ms': (first_idx.R.Begin, first_idx.R.End),
            'comp_type': packet['comp_type'],
            'num_samples': n_samples,
            'num_channels': n_channels
        }

    def plot_waveform(self, waveform: List[int], sample_rate: int, out_path: Path, title: str):
        """Plot waveform to PNG using matplotlib if available."""
        try:
            import matplotlib.pyplot as plt
        except ImportError:
            raise ImportError("matplotlib is required for plotting. Install with pip install matplotlib")

        duration_sec = len(waveform) / sample_rate if sample_rate else 0
        times = [i / sample_rate for i in range(len(waveform))]

        plt.figure(figsize=(10, 4))
        plt.plot(times, waveform, linewidth=0.8)
        plt.title(title)
        plt.xlabel('Time (s)')
        plt.ylabel('Sample (raw)')
        plt.xlim(0, duration_sec)
        plt.tight_layout()
        out_path.parent.mkdir(parents=True, exist_ok=True)
        plt.savefig(out_path)
        plt.close()
    
    def validate_structure(self):
        """Step 10: Validation checks (hard failures if violated)"""
        self.log("Validating structure")
        
        errors = []
        
        # Number of channels read == Recording.ChannelCount
        if len(self.channels) != self.recording.ChannelCount:
            errors.append(
                f"Channel count mismatch: Expected {self.recording.ChannelCount}, "
                f"got {len(self.channels)}"
            )
        
        # Number of pages read == Recording.PageCount
        if len(self.pages) != self.recording.PageCount:
            errors.append(
                f"Page count mismatch: Expected {self.recording.PageCount}, "
                f"got {len(self.pages)}"
            )
        
        # Every ChannelDisplayInfo.ChannelIndex exists in Channel table
        for disp in self.channel_display_info:
            if disp.ChannelIndex not in self.channels:
                errors.append(
                    f"ChannelDisplayInfo references non-existent ChannelIndex: "
                    f"{disp.ChannelIndex}"
                )
        
        # Page.NumChannels == number of ChannelDisplayInfo entries read per page
        total_disp_channels = sum(page.NumChannels for page in self.pages)
        if len(self.channel_display_info) != total_disp_channels:
            errors.append(
                f"ChannelDisplayInfo count mismatch: Expected {total_disp_channels}, "
                f"got {len(self.channel_display_info)}"
            )
        
        if errors:
            raise ValueError("Validation failed:\n  " + "\n  ".join(errors))
        
        self.log("✓ All validation checks passed")
    
    def load_and_validate(self):
        """Main entry point: Execute Phase 1 algorithm
        
        Section 10.2: Summary Algorithm
        """
        self.read_file()
        self.validate_file_header()
        self.read_trailer()
        self.read_toc()
        self.read_recording_metadata()
        self.read_page_metadata()
        self.read_channel_metadata()
        self.read_data_indices()
        self.validate_structure()
    
    def get_summary(self) -> Dict:
        """Generate human-readable and machine-readable summary"""
        
        # Map scroll rate values to descriptions
        scroll_rate_map = {
            0xFFFFFFFF: "Unspecified",
            0x00: "1600 mm/sec", 0x01: "1200 mm/sec", 0x02: "800 mm/sec",
            0x03: "400 mm/sec", 0x04: "200 mm/sec", 0x05: "100 mm/sec",
            0x06: "67 mm/sec", 0x07: "50 mm/sec", 0x08: "40 mm/sec",
            0x09: "33 mm/sec", 0x0A: "25 mm/sec", 0x0B: "20 mm/sec",
            0x0C: "13 mm/sec", 0x0D: "6 mm/sec", 0x0E: "3 mm/sec",
            0x0F: "1 mm/sec"
        }
        
        # Map recording type
        recording_type_map = {
            RecordingType.SIM_RECORDING: "SimRecording",
            RecordingType.AMP_RECORDING: "AmpRecording"
        }
        
        summary = {
            'file': {
                'path': str(self.filepath),
                'size_bytes': self.file_size,
                'format_version': '3.0'
            },
            'trailer': {
                'recording_time_range_ms': {
                    'begin': self.trailer.R.Begin,
                    'end': self.trailer.R.End,
                    'duration': self.trailer.R.End - self.trailer.R.Begin
                },
                'toc_offset': self.trailer.TocOffset
            },
            'recording': {
                'rec_id': self.recording.RecID,
                'type': recording_type_map.get(self.recording.Type, f"Unknown({hex(self.recording.Type)})"),
                'sample_rate_hz': self.recording.SampleRate,
                'channel_count': self.recording.ChannelCount,
                'page_count': self.recording.PageCount,
                'time': self.recording.Time
            },
            'pages': [],
            'channels': [],
            'index_counts': {
                'recording': len(self.recording_indices),
                'page': len(self.page_indices),
                'channel': len(self.channel_indices),
                'data': len(self.data_indices)
            }
        }
        
        # Add page information
        for page in self.pages:
            scroll_rate_desc = scroll_rate_map.get(
                page.ScrollRate & 0xFFFFFFFF,
                f"Unknown({hex(page.ScrollRate)})"
            )
            summary['pages'].append({
                'name': page.PageName,
                'scroll_rate': scroll_rate_desc,
                'num_channels': page.NumChannels
            })
        
        # Add channel information
        for ch_idx in sorted(self.channels.keys()):
            channel = self.channels[ch_idx]
            ch_info = {
                'index': channel.ChannelIndex,
                'name': channel.ChannelName,
                'type': hex(channel.ChannelType),
                'data_offset': channel.DataOffset,
                'properties': {}
            }
            
            # Normalize gain/filter info
            if 'Gain' in channel.Properties:
                ch_info['properties']['gain'] = hex(channel.Properties['Gain'])
            if 'HighFreq' in channel.Properties:
                ch_info['properties']['high_freq'] = channel.Properties['HighFreq']
            if 'LowFreq' in channel.Properties:
                ch_info['properties']['low_freq'] = channel.Properties['LowFreq']
            if 'Notch' in channel.Properties:
                ch_info['properties']['notch'] = channel.Properties['Notch']
            if 'PosElectrode' in channel.Properties:
                ch_info['properties']['pos_electrode'] = channel.Properties['PosElectrode']
            if 'NegElectrode' in channel.Properties:
                ch_info['properties']['neg_electrode'] = channel.Properties['NegElectrode']
            
            summary['channels'].append(ch_info)
        
        return summary
    
    def print_summary(self):
        """Print human-readable summary to stdout"""
        summary = self.get_summary()
        
        # Calculate data statistics
        duration_ms = summary['trailer']['recording_time_range_ms']['duration']
        duration_sec = duration_ms / 1000.0
        duration_min = duration_sec / 60.0
        sample_rate = summary['recording']['sample_rate_hz']
        channel_count = summary['recording']['channel_count']
        
        # Estimate samples per channel
        samples_per_channel = int((duration_ms / 1000.0) * sample_rate)
        total_samples = samples_per_channel * channel_count
        
        print("\n" + "=" * 80)
        print("LABSYSTEM PRO RECORDING FILE SUMMARY")
        print("=" * 80)
        
        print(f"\nFile: {summary['file']['path']}")
        print(f"  Size: {summary['file']['size_bytes']:,} bytes ({summary['file']['size_bytes'] / 1024 / 1024:.1f} MB)")
        print(f"  Format: v{summary['file']['format_version']}")
        
        print(f"\nRecording Overview:")
        print(f"  RecID: {summary['recording']['rec_id']}")
        print(f"  Type: {summary['recording']['type']}")
        print(f"  Duration: {duration_min:.2f} min ({duration_sec:.1f} sec, {duration_ms} ms)")
        print(f"  Sample Rate: {sample_rate:,} Hz")
        print(f"  Channels: {channel_count}")
        print(f"  Pages: {summary['recording']['page_count']}")
        
        print(f"\nData Statistics:")
        print(f"  Estimated Samples/Channel: {samples_per_channel:,}")
        print(f"  Total Samples (all channels): {total_samples:,}")
        print(f"  Data Packets: {summary['index_counts']['data']:,}")
        
        print(f"\nPages ({len(summary['pages'])}):")
        for i, page in enumerate(summary['pages'], 1):
            print(f"  {i:2d}. {page['name']:30s} ({page['num_channels']:3d} channels)")
        
        print(f"\nChannels ({len(summary['channels'])}):")
        print(f"  {'Idx':<5} {'Name':<40} {'Type':<8} {'DataOffset':<6}")
        print(f"  {'-'*5} {'-'*40} {'-'*8} {'-'*6}")
        for ch in summary['channels']:
            ch_name = ch['name'] if ch['name'] else '<unnamed>'
            print(f"  {ch['index']:<5} {ch_name:<40} {ch['type']:<8} {ch['data_offset']:<6}")
        
        print("\n" + "=" * 80)
        print("[OK] PHASE 1 COMPLETE - Structure and metadata validated successfully")
        print("=" * 80 + "\n")


# ============================================================================
# CLI Entry Point
# ============================================================================

def main():
    parser = argparse.ArgumentParser(
        description='LabSystem PRO Recording File Reader (Phase 1: Metadata Validation)',
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
Example usage:
  python lspro_rec_dump.py --rec recording.rec --verbose
  python lspro_rec_dump.py --rec recording.rec --out output.json
  
Reference: LSPRO_Developer.md Section 10
        """
    )
    
    parser.add_argument(
        '--rec',
        type=Path,
        required=True,
        help='Path to the .rec file to read'
    )
    
    parser.add_argument(
        '--out',
        type=Path,
        help='Optional path for JSON output'
    )
    
    parser.add_argument(
        '--verbose',
        action='store_true',
        help='Enable verbose logging'
    )

    parser.add_argument(
        '--preview-12lead',
        action='store_true',
        help='Generate a 12-lead preview PNG (debug helper)'
    )

    parser.add_argument(
        '--preview-start-min',
        type=float,
        default=30.0,
        help='Start time in minutes for the preview window'
    )

    parser.add_argument(
        '--preview-duration-sec',
        type=float,
        default=10.0,
        help='Duration of the preview window in seconds'
    )

    parser.add_argument(
        '--preview-out',
        type=Path,
        default=Path('output/preview_12lead.png'),
        help='Output path for the 12-lead preview PNG'
    )
    
    args = parser.parse_args()
    
    # Validate input file
    if not args.rec.exists():
        print(f"Error: File not found: {args.rec}", file=sys.stderr)
        sys.exit(1)
    
    if not args.rec.suffix.lower() == '.rec':
        print(f"Warning: File does not have .rec extension: {args.rec}", file=sys.stderr)
    
    try:
        # Create reader and load file
        reader = LSProRecordingReader(args.rec, verbose=args.verbose)
        reader.load_and_validate()
        
        # Print summary to console
        reader.print_summary()
        
        # Export JSON if requested
        if args.out:
            summary = reader.get_summary()
            with open(args.out, 'w', encoding='utf-8') as f:
                json.dump(summary, f, indent=2, ensure_ascii=False)
            print(f"JSON output written to: {args.out}")

        if args.preview_12lead:
            start_ms = int(args.preview_start_min * 60_000)
            duration_ms = int(args.preview_duration_sec * 1000)
            leads = reader.build_12lead_preview(start_ms, duration_ms)
            reader.plot_12lead_grid(
                leads,
                reader.recording.SampleRate,
                args.preview_out,
                title=f"12-Lead Preview @ {args.preview_start_min:.2f} min"
            )
            print(f"12-lead preview written to: {args.preview_out}")
        
        sys.exit(0)
        
    except Exception as e:
        print(f"\nError: {e}", file=sys.stderr)
        if args.verbose:
            import traceback
            traceback.print_exc()
        sys.exit(1)


if __name__ == '__main__':
    main()
