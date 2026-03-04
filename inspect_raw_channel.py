#!/usr/bin/env python3
"""
Inspect raw bytes of channel structures in detail
"""

import struct
from pathlib import Path

def find_channel_at_offset():
    """Read and inspect a specific channel offset from indices"""
    
    rec_file = Path("Reyna, Renato [23220466] Jun-27-2025_Archived_on_Fri Jun 27 16-46-26 2025") / "20250627-1314-001.rec"
    
    if not rec_file.exists():
        print(f"File not found: {rec_file}")
        return
    
    with open(rec_file, 'rb') as f:
        data = f.read()
    
    # We need to read this file properly using the index structure
    # For now, let's find the TOC offset from the trailer
    file_size = len(data)
    trailer_offset = file_size - 20  # 8 (PacketHeader) + 12 (Trailer)
    
    print(f"File size: {file_size}")
    print(f"Trailer offset: {trailer_offset}")
    
    # Read trailer
    packet_type, packet_size = struct.unpack_from('<ii', data, trailer_offset)
    print(f"Trailer PacketHeader: type={hex(packet_type)}, size={packet_size}")
    
    # Read Trailer structure
    r_begin, r_end, toc_offset = struct.unpack_from('<iii', data, trailer_offset + 8)
    print(f"Trailer.R: begin={r_begin}, end={r_end}")
    print(f"Trailer.TocOffset: {toc_offset}")
    
    # Read TOC
    toc_type, toc_size = struct.unpack_from('<ii', data, toc_offset)
    print(f"\nTOC PacketHeader: type={hex(toc_type)}, size={toc_size}")
    
    # Read TOC NumElements
    num_toc_elements, = struct.unpack_from('<I', data, toc_offset + 8)
    print(f"TOC.NumElements: {num_toc_elements}")
    
    # Find Channel master index
    toc_elem_offset = toc_offset + 12
    for i in range(num_toc_elements):
        elem_type, elem_offset = struct.unpack_from('<II', data, toc_elem_offset + i * 8)
        print(f"  TOC[{i}]: type={hex(elem_type)}, offset={elem_offset}")
        
        if elem_type == 0x0A:  # CHANNEL
            print(f"\n  Found CHANNEL Master Index at offset {elem_offset}")
            
            # Read the master index
            mi_type, mi_size = struct.unpack_from('<ii', data, elem_offset)
            print(f"    Master Index PacketHeader: type={hex(mi_type)}, size={mi_size}")
            
            mi_idx_type, mi_num_elems = struct.unpack_from('<ii', data, elem_offset + 8)
            print(f"    Master Index: type={hex(mi_idx_type)}, num_elements={mi_num_elems}")
            
            # Read first secondary index
            si_begin, si_end, si_offset = struct.unpack_from('<iii', data, elem_offset + 16)
            print(f"    First element: Range=({si_begin},{si_end}), offset={si_offset}")
            
            # Read the secondary index
            si_type, si_size = struct.unpack_from('<ii', data, si_offset)
            print(f"\n    Secondary Index PacketHeader: type={hex(si_type)}, size={si_size}")
            
            si_idx_type, si_num_elems = struct.unpack_from('<ii', data, si_offset + 8)
            print(f"    Secondary Index: type={hex(si_idx_type)}, num_elements={si_num_elems}")
            
            # Read first channel offset
            ch_begin, ch_end, ch_offset = struct.unpack_from('<iii', data, si_offset + 16)
            print(f"    First channel element: Range=({ch_begin},{ch_end}), offset={ch_offset}")
            
            # Now read the actual Channel structure
            ch_type, ch_size = struct.unpack_from('<ii', data, ch_offset)
            print(f"\n    Channel PacketHeader: type={hex(ch_type)}, size={ch_size}")
            
            # Read Channel structure
            num_bytes, reserved1, data_offset, channel_index = struct.unpack_from('<iiii', data, ch_offset + 8)
            channel_type, flags, name_length, reserved2 = struct.unpack_from('<IIii', data, ch_offset + 8 + 16)
            
            print(f"    Channel structure:")
            print(f"      NumBytes: {num_bytes}")
            print(f"      ChannelIndex: {channel_index}")
            print(f"      ChannelType: {hex(channel_type)}")
            print(f"      NameLength: {name_length}")
            
            # Show raw bytes of the name area
            name_area_start = ch_offset + 8 + 32 + 20  # Assuming 20 bytes for properties
            print(f"\n    Name area starts at offset {name_area_start} (hex: {name_area_start:08x})")
            
            # Show 200 bytes of raw data
            raw_data = data[name_area_start:name_area_start + 200]
            print(f"    Raw hex (first 200 bytes):")
            for i in range(0, min(200, len(raw_data)), 16):
                hex_str = ' '.join(f'{b:02x}' for b in raw_data[i:i+16])
                try:
                    ascii_str = ''.join(chr(b) if 32 <= b < 127 else '.' for b in raw_data[i:i+16])
                except:
                    ascii_str = ''
                print(f"      {name_area_start + i:08x}: {hex_str:<48} {ascii_str}")
            
            # Try to decode the name using NameLength
            if name_length > 0:
                name_bytes = data[name_area_start:name_area_start + name_length * 2]
                try:
                    channel_name = name_bytes.decode('utf-16le', errors='ignore')
                    print(f"\n    Decoded name (using NameLength={name_length}): '{channel_name}'")
                except Exception as e:
                    print(f"    Error decoding: {e}")
            
            break

if __name__ == '__main__':
    find_channel_at_offset()
