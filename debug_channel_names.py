#!/usr/bin/env python3
"""
Debug script to inspect channel name extraction from a .rec file
"""

import struct
from pathlib import Path

def inspect_channel_names(filepath):
    """Read and inspect channel names from the file"""
    
    with open(filepath, 'rb') as f:
        data = f.read()
    
    # Quick navigation to first channel
    # For simplicity, we'll look for channel packets by scanning for packet type 0x0A (CHANNEL)
    
    print("Scanning for CHANNEL packets (type 0x0A)...\n")
    
    count = 0
    i = 0
    while i < len(data) - 100 and count < 10:
        # Look for PacketType == 0x0A (CHANNEL) followed by PacketSize
        if i + 8 < len(data):
            packet_type, packet_size = struct.unpack_from('<ii', data, i)
            if packet_type == 0x0A:  # CHANNEL packet
                print(f"Found CHANNEL packet at offset {i}")
                print(f"  PacketType: {hex(packet_type)}")
                print(f"  PacketSize: {packet_size}")
                
                # Channel structure starts at i + 8 (after packet header)
                ch_offset = i + 8
                
                # Read Channel header fields
                num_bytes, reserved1, data_offset, channel_index = struct.unpack_from('<iiii', data, ch_offset)
                channel_type, flags, name_length, reserved2 = struct.unpack_from('<IIii', data, ch_offset + 16)
                
                print(f"  NumBytes: {num_bytes}")
                print(f"  ChannelIndex: {channel_index}")
                print(f"  ChannelType: {hex(channel_type)}")
                print(f"  NameLength: {name_length}")
                
                # Properties start at offset 32 from channel start
                # For now, let's assume 20 bytes of properties (most common)
                properties_size = 20
                name_start = ch_offset + 32 + properties_size
                
                # Read raw bytes for the name area
                # Read up to 100 bytes to see what's there
                name_area = data[name_start:name_start + 100]
                print(f"  Name area (first 100 bytes, hex):")
                print(f"    {name_area[:100].hex()}")
                
                # Try decoding as UTF-16LE
                try:
                    # Decode as UTF-16LE and show first 50 chars
                    decoded = name_area[:100].decode('utf-16le', errors='replace')
                    print(f"  Name area (UTF-16LE): {repr(decoded[:50])}")
                    
                    # Find null terminator
                    null_pos = decoded.find('\x00')
                    if null_pos > 0:
                        channel_name = decoded[:null_pos]
                        print(f"  Extracted name: '{channel_name}'")
                    else:
                        print(f"  No null terminator found in first 100 bytes")
                except Exception as e:
                    print(f"  Error decoding: {e}")
                
                print()
                count += 1
                i += packet_size + 8  # Move to next packet
            else:
                i += 1
        else:
            i += 1

if __name__ == '__main__':
    rec_file = Path("Reyna, Renato [23220466] Jun-27-2025_Archived_on_Fri Jun 27 16-46-26 2025") / "20250627-1314-001.rec"
    if rec_file.exists():
        inspect_channel_names(rec_file)
    else:
        print(f"File not found: {rec_file}")
