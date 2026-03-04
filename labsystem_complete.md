# Developer Documentation: Reading LABSYSTEM PRO™ EP Recording Platform — Recording Data File

## Table of Contents
- 1. PURPOSE
- 2. SCOPE
- 3. ASSUMPTIONS
  - 3.1. Limitations and Non-Goals
- 4. QUICK START FOR DEVELOPERS
  - 4.1. High-Level Procedure
- 5. LABSYSTEM PRO RECORDING FILE (.REC FILE)
  - 5.1. Introduction
  - 5.2. Overview of recording file format
  - 5.3. Acronyms and terms
  - 5.4. Notations
  - 5.5. Endianness (or "byte-order")
  - 5.6. Storage and Alignment of Structures
  - 5.7. Color values
- 6. PRIMITIVE DATA TYPE DEFINITION
- 7. USER-DEFINED DATA TYPES AND CONSTANTS
  - 7.1. FILETIME structure
  - 7.2. Range structure
  - 7.3. Recording Type
  - 7.4. SimRecording Constants
  - 7.5. AmpRecording Constants
  - 7.6. AmpChannelType
  - 7.7. ECGGain
  - 7.8. ICGGain
  - 7.9. BPGain
  - 7.10. Scroll Rate Constants
  - 7.11. Channel Scale Constants
  - 7.12. Packet Types
- 8. GENERIC PACKET STRUCTURE
  - 8.1. PacketHeader
  - 8.2. PacketData
- 9. STRUCTURE OF PACKET TYPES
  - 9.1. FileHeader
  - 9.2. Recording
  - 9.3. Page
  - 9.4. ChannelDisplayInfo
  - 9.5. Channel
  - 9.6. Data
  - 9.7. Index
  - 9.8. TOC
  - 9.9. Trailer
- 10. FLOW CHART — READING RECORDING FILE
  - 10.1. Step-by-step description
  - 10.2. Summary algorithm — reading a recording file

- 10.3. Implementation notes
- 11. APPENDIX: Hex view of Recording
- 12. RECOMMENDATION FOR MAKING RECORDING FILE READER
  - 12.1. Programming Language
  - 12.2. Choosing Data Structures
  - 12.3. Strategy for Reading Packets
  - 12.4. Data Validation, Error/Exception Handling
  - 12.5. Interpretation of the Decoded Data Buffer
- 13. Appendix: Data Packet Decoder
  - 13.1. Background about Data compression setting in LabSystem PRO
  - 13.2. Code Listing

# 1. PURPOSE

This document defines the LabSystem PRO recording file format (.rec file) and serves as a developer guide for implementing software that reads, decodes, and interprets these files.

It is intended to enable developers to:
- Identify and validate a LabSystem PRO recording file.
- Navigate the file structure (header, indices, pages, channels, data, TOC, trailer).
- Decode waveform data and convert it to engineering units suitable for analysis or display.
- Extract channel and page metadata required to reproduce or repurpose the recorded signals.

Unless otherwise noted, this document describes the LabSystem PRO recording file format version 3.0.

# 2. SCOPE

This document is limited to the information required to read and interpret existing LabSystem PRO recording files (.rec) produced by the system.

Specifically, this guide describes how to:
- Understand the recording file format and overall structure (header, indices, pages, channels, data, TOC, trailer).
- Read, decode, and extract waveform data from Data packets.
- Read channel-specific information for each channel (for example, channel name, number, gain, filter settings, sample rate, and channel type).
- Read and interpret page-related information (for example, page names, scroll rate, and channel layout information).

This document does not:
- Define how LabSystem PRO internally generates or writes recording files.
- Specify how to modify or write .rec files.
- Describe the clinical interpretation of ECG/IC/BP signals.
- Provide a complete specification for handling corrupt, partial, or malformed files (only basic guidance is given elsewhere).
- Specify UI/UX requirements for displaying the decoded data.

## 3. Assumptions

This document describes how to read and interpret a LabSystem PRO recording file (.rec) that has been written successfully by LabSystem PRO and is structurally complete.

Unless explicitly stated otherwise, the following assumptions apply:
- The recording file was created by a supported version of LabSystem PRO using the recording file format version described in this document.
- The file is not corrupted or truncated and contains all required packets: FileHeader, Trailer, TOC, Master Indexes, and Secondary Indexes.
- Packet headers (types and sizes) are internally consistent.
- The reader implementation has access to standard binary file I/O and can interpret multi-byte values in little-endian format as described later in this guide.

Note: A recording file may be partial or incomplete if LabSystem PRO is terminated while a case recording is ongoing. Such files may be missing the Trailer, TOC, or some Indexes.

### 3.1. Limitations and Non-Goals

Handling of partially written or corrupted recording files is not fully specified in this document. In particular, it does not:
- Define how to repair or recover incomplete .rec files.
- Guarantee behavior when required packets (for example, Trailer, TOC, Indexes) are missing, duplicated, or inconsistent.
- Specify a complete error-handling or recovery strategy for every possible file defect.

Implementation guidance:
- A reader may choose to validate packet headers while scanning the file and stop with a clear error if unexpected values are found.
- If critical structures such as the Trailer or TOC are missing, utilities should treat the file as corrupt or incomplete and avoid interpreting waveform data beyond what can be safely verified.

## 4. Quick Start for Developers

This section provides a practical, implementation-oriented overview of how to read a LabSystem PRO recording file (.rec). It is intended as a roadmap for developers before they dive into the detailed structure descriptions in later sections.

### 4.1. High-Level Procedure

To read and interpret a LabSystem PRO recording file, a typical implementation performs the following steps:

1. Open and validate the file
   - Open the .rec file in binary mode.
   - Read the FileHeader at the beginning of the file.
   - Validate the recording file format version (for example, version 3.0) using the Version fields.
   - If the version is not supported by the utility, stop and report an error or warning.

2. Locate the Trailer and TOC
   - Seek to the end of the file and read the Trailer structure (including its PacketHeader).
   - Use the Trailer.TocOffset field to locate the Table of Contents (TOC).

## Procedure (continued)

2. Locate the Trailer and TOC (continued)
- Seek to TocOffset and read the TOC packet.

3. Read Master and Secondary Indexes
- The TOC contains one or more Master Indexes for each packet type (for example, Recording, Page, Channel, Data).
- For each packet type:
  - Read the corresponding Master Index.
  - For each Master Index entry, read the referenced Secondary Index.
  - Each Secondary Index entry points to an actual packet of that type in the file.

4. Read logical metadata objects
- Recording: Follow the Recording indexes to read the Recording packet. Use the last valid Recording entry as the final recording configuration.
- Pages: Follow the Page indexes to read all Page packets and associated ChannelDisplayInfo data to understand the page layout and display configuration.
- Channels: Follow the Channel indexes to read all Channel packets and build channel metadata, including channel name, number, type, gain, filter settings, and sample rate.

5. Locate Data packets for the desired time range
- Use the Data Master and Secondary Indexes to find Data packets that intersect a requested time range (for example, start time and end time in milliseconds).
- For each Data index entry that falls within the requested range:
  - Use the stored offset to seek to the corresponding Data packet in the file.
  - Read the Data packet (header and payload).

6. Decode waveform samples
- Use Data.CompType and Data.NumSampleBytes fields to determine the compression format of the waveform samples.
- Select the appropriate decoder function or routine (for example, for 12-bit or 16-bit compressed data).
- Decode the payload into a flat array of raw sample values, typically represented as 16-bit integers (INT16).

7. De-interleave and scale samples
- Use Data.NumChannels and Data.NumSamples to interpret the decoded samples.
- Samples are typically interleaved across channels in the following order:
  - ch0_sample0, ch1_sample0, ..., chN_sample0, ch0_sample1, ch1_sample1, ..., chN_sample1, and so on.
- De-interleave the flat sample array into separate per-channel arrays.
- Apply channel-specific scaling and gain, along with any required conversion factors, to convert raw sample values (ADC counts) into engineering units (for example, millivolts).

8. Export or visualize the data
- Once per-channel arrays and their corresponding timestamps are available, a utility can:
  - Export data to CSV, JSON, or another target format.
  - Plot waveforms for review.
  - Compute measurements or perform additional analysis based on the decoded signals.

This high-level procedure can be implemented in any language that supports binary file I/O, using the detailed packet definitions and field descriptions in the following sections.

# 5. LabSystem PRO recording file (.rec file)

## 5.1 Introduction
LabSystem PRO generates one or more binary recording files (.rec) that contain the waveform data (for example, ECG, intracardiac, and blood pressure signals) received from the amplifier, along with the information required to display those signals.

While a recording is in progress, LabSystem PRO may start a new recording file whenever certain properties change, so that each file remains internally consistent. A new .rec file is created if any of the following is modified:
- Page properties
- Channel or channel group properties
- Amplifier configuration

All recording files for a patient are stored in that patient’s sub-directory under the PatientData directory, using the .rec file extension. Filenames typically include a timestamp and a counter that indicates the sequence of recordings for that patient (for example, 20210125_143512_0001.rec). This makes it possible to sort and process recordings chronologically.

Figure: Snapshot of recording files in a LabSystem PRO patient folder

## 5.2 Overview of recording file format
The recording file begins with a FileHeader packet and ends with a Trailer packet. The FileHeader is always located at file offset 0 (the beginning of the file), and the Trailer is always located at a fixed, well-defined position near the end of the file.

Most of the other packets in the recording file are not stored at fixed locations. Instead, they are located at file positions (File Offsets) that are pointed to by other structures. The positions of packets such as Recording, Page, Channel, Data, and Index packets are discovered by reading and following:
- The Trailer
- The Table of Contents (TOC) packet
- Master Index packets
- Secondary Index packets

In other words, the FileHeader and Trailer have fixed positions in the file, while the positions of all other packets are determined indirectly through these index and TOC structures.

## Overview of Recording File

The recording file is composed of a mixture of fixed-size and variable-size packets. Conceptually:
- Some packet types have a fixed size and layout.
- Other packet types have variable size, for example because they contain arrays or variable-length data.

Figure 2 illustrates the overall layout:
- The file begins at File Offset 0.
- The file ends at File End, where the Trailer resides.
- A series of fixed-size and variable-size packets are interleaved between the FileHeader and Trailer.

Notation and legend used by the figure:
- Fixed size packet — packet whose size is constant and known at design time.
- Variable size packet — packet whose size can vary, typically because it contains variable-length data.
- (1…*) — one to many packets of that type may be present.
- (N) — exactly N packets of that type are present.

This overview provides a high-level picture of how different packet types are arranged within the file. Detailed definitions of each packet type and the index structures appear in the sections that follow.

Figure: Stacked overview of the recording file layout from File Header at File Offset 0 through interleaved Page, Channel/DisplayInfo, Secondary Index, Data, Master Index, and TOC, ending with Trailer at File End; colors indicate fixed vs variable-size packets and labels show multiplicities (1…*, N).

## 5.3. Acronyms and terms

| # | Acronym/Term | Meaning |
|---|---|---|
| 1 | mm/sec | Millimeter per second. |
| 2 | mmHg | Millimeter of mercury. |
| 3 | mV | Millivolt. |
| 4 | File Offset | The relative position read from the file of a data structure relative to the beginning of the file. File Offset is specified in bytes. |
| 5 | Byte Offset | The relative position of a field or member in a data structure from the beginning of the structure. Assumes the structure as a 0-based byte array. |
| 6 | Time Range | A range in milliseconds with a begin and end time value. |
| 7 | Index | An index contains a Time Range mapped to a File Offset. |
| 8 | TOC Packet | Table of Contents packet. |
| 9 | Trailer Packet | A packet that always exists at the end of the file. |
| 10 | Page | A named collection of Channels as created in LabSystem PRO. |
| 11 | Channel | A named stream of the signal which exists in the recording file. |

## 5.4. Notations

| Notation | Meaning |
|---|---|
| [...] | Array of variable size. The number of elements is not fixed and is defined by a separate length field or by context. |
| (N) | Array of fixed size N. The number of elements is constant and known at design time. |
| [K] | Element at index K in a 0-based array (the first element is index 0; the second is index 1; and so on). |

## 5.5. Endianness (or “byte-order”)

LabSystem PRO recording files, when recorded and stored, contain all binary data in little-endian format. All binary representations of data structures and example byte sequences shown in this document are ordered in little-endian format. This means:
- For multi-byte values (for example INT16, INT32, UINT32, DWORD, DOUBLE), the least significant byte is stored at the lowest address (earliest file position).
- When reading the recording file, implementations must interpret all multi-byte values as little-endian, regardless of the endianness of the host system.

If a reader is implemented on a big-endian architecture, it must convert every multi-byte value from little-endian byte order to the host byte order before use.

## 5.6. Storage and Alignment of Structures

Structure members are stored sequentially in the order in which they are declared. The byte offsets shown in this document provide the location of each member within the structure.

Microsoft Visual C++ has a compiler option /Zp[n] where n can be 1, 2, 4, 8, or 16. The /Zp[n] option controls how structure data is packed into memory. LabSystem PRO has been compiled with /Zp8.

Every data object has an alignment requirement. For structures, the alignment requirement is the largest alignment requirement of any of its members.

Every object is allocated an offset so that:
- offset % alignment-requirement = 0

The alignment requirement for a member is the smaller of:
- The size of the structure member, and
- The packing size used by the compiler (8 bytes for LabSystem PRO).

If the total size of a structure is not aligned to the byte boundary required for its largest member, the compiler adds padding bytes to the structure.

Array elements are always contiguous and are not padded with extra bytes between elements. For arrays, the alignment requirement is the size of the element type of the array.

When you define equivalent structures in your own code, you must:
- Use 8-byte packing (or the equivalent packing/alignment setting in your compiler or language), and
- Verify that the total structure size and member offsets match the values given in the “Byte Offset” and “Size (bytes)” columns in this document.

This strict matching is only required if you directly map binary data into structures. If you read fields individually using explicit offsets, you do not depend on the compiler’s packing behavior.

### 5.6.1. Notes about packing and alignment in this document
- The structures in this document were compiled with /Zp8 (8-byte packing), which is the pack/alignment setting used by the LabSystem PRO build.
- The structures were compiled into a 32-bit (x86) program.
- Byte padding has been added to the ChannelDisplayInfo structure to correctly align its members (for example, padding after some members and at the end of the structure) so that the total size of the structure is aligned to an 8-byte boundary.
- File Offsets mentioned in this document are absolute byte positions within the file and do not need to be adjusted for packing or alignment. They always refer to the on-disk layout.

## 5.7. Color values
The color values used in the recording file and in this document have the following hexadecimal form: 0x00bbggrr

In this representation:
- The low-order byte (rr) contains a value for the relative intensity of red.
- The second byte (gg) contains a value for the relative intensity of green.
- The third byte (bb) contains a value for the relative intensity of blue.
- The high-order byte must always be zero (0x00).

The maximum value for any single color byte is 0xFF.

These color values are used, for example, in the ChannelDisplayInfo.Color field to specify the color used to draw the channel sample data.

## 6. Primitive Data Type Definition

This document uses the following data types while describing the data structures of the recording file.

| # | Data Type | Description | Size (bytes) |
|---|-----------|-------------|--------------|
| 1 | INT32  | Signed 32-bit integer | 4 |
| 2 | INT16  | Signed 16-bit integer | 2 |
| 3 | INT8   | Signed 8-bit integer  | 1 |
| 4 | UINT32 | Unsigned 32-bit integer | 4 |
| 5 | DWORD  | Unsigned 32-bit long | 4 |
| 6 | WCHAR  | 16-bit Unicode character | 2 |
| 7 | BYTE   | A single byte | 1 |
| 8 | DOUBLE | Double-precision floating-point value | 8 |

## 7. User-Defined Data Types and Constants

The following are the user-defined types and constants that are used in the recording file. They provide standard representations for time ranges and recording types, and define constant values used with simulated and amplifier-based recordings.

### 7.1. FILETIME structure

The FILETIME structure represents the number of 100-nanosecond intervals since January 1, 1601. The structure consists of two 32-bit values that combine to form a single 64-bit value.

| # | Data Type | Member Name | Byte Offset | Size (bytes) | Description |
|---|-----------|-------------|-------------|--------------|-------------|
| 1 | DWORD | LowDateTime  | 0 | 4 | Low part of 64-bit value. |
| 2 | DWORD | HighDateTime | 4 | 4 | High part of 64-bit value. |

When combined, HighDateTime and LowDateTime form a 64-bit count of 100-nanosecond intervals since 1‑Jan‑1601.

### 7.2. Range structure

A Range structure specifies a Time Range containing begin and end values in milliseconds.

- The duration of a Range is computed as: End – Begin.
- A Range is inclusive of the Begin value and exclusive of the End value.
  - Example:
    - Range1 = [0, 32]
    - Range2 = [32, 64]
    - Time value 32 is not included in Range1 but is included in Range2.

In some packets, a Range structure can contain numeric values representing a sequence or count of objects instead of time. Examples of such uses (refer to IndexElement) include:
- Master Index – Recording
- Secondary Index – Recording

- Master Index – Page
- Secondary Index – Page
- Master Index – Channel
- Secondary Index – Channel

In these cases, Begin and End represent object index ranges rather than milliseconds.

Range structure
| # | Data Type | Member Name | Byte Offset | Size (bytes) | Description |
|---|-----------|-------------|-------------|--------------|-------------|
| 1 | INT32 | Begin | 0 | 4 | Start of the Time Range in milliseconds OR start of the sequence/count of objects. |
| 2 | INT32 | End | 4 | 4 | End of the Time Range in milliseconds OR end of the sequence/count of objects. |

## 7.3 Recording Type
The following table defines the Recording Type identifiers and their values.

| # | Identifier | Hex Value | Description |
|---|------------|-----------|-------------|
| 1 | SimRecording | 0x01 | Represents a recording which contains simulated ECG/IC/BP signals (also known as Playback signals in LabSystem PRO). Note: SimRecording is not common on a clinical LabSystem PRO system. |
| 2 | AmpRecording | 0x02 | Represents a recording which contains signals received from Clearsign Amplifier. |

## 7.4 SimRecording Constants
The following section defines the constants used with a recording containing simulated signals. The Recording structure in the file differentiates between a SimRecording or AmpRecording (refer to Recording Type).

### 7.4.1 SimChannelType
The following constants define the Channel Type constants based on their source module for a SimRecording.

Note: Some constants exist for historical reasons and may never get used. These are mentioned for completeness.

| # | Identifier | Hex Value | Description |
|---|-----------|-----------|-------------|
| 1 | IC | 0x01 | Intra Cardiac Module Channel. |
| 2 | ECG | 0x02 | ECG Module channel. |
| 3 | AIC | 0x03 | Advanced Intracardiac Module Channel. |
| 4 | ECG_PLUS | 0x04 | ECG+ Module channel. |

| 5 | HLII | 0x05 | High-Level Isolated Input Module Channel. |
| 6 | VLEAD | 0x06 | VLead Module channel. |
| 7 | ECG_BP | 0x82 | ECG BP Channel. |
| 8 | ECG_PLUS_BP | 0x84 | ECG+ BP Channel. |
| 9 | VLEAD_BP | 0x86 | VLead BP Channel. |

### 7.4.2. ECGGain (SimRecording)
The following constants define the ECG Gain constants for a SimRecording.

| # | Identifier | Hex Value | Description |
|---|------------|-----------|-------------|
| 1 | ECG_Gain_p5mv | 0x80 | 0.5 mV gain. |
| 2 | ECG_Gain_1mv  | 0x40 | 1 mV gain. |
| 3 | ECG_Gain_2mv  | 0x20 | 2 mV gain. |
| 4 | ECG_Gain_5mv  | 0x10 | 5 mV gain. |

### 7.4.3. ICGain (SimRecording)
The following constants define the IC Channel Gain constants for a SimRecording.

| # | Identifier | Hex Value | Description |
|---|------------|-----------|-------------|
| 1 | IC_Gain_1mv   | 0x07 | 1 mV gain. |
| 2 | IC_Gain_2mv   | 0x06 | 2 mV gain. |
| 3 | IC_Gain_5mv   | 0x05 | 5 mV gain. |
| 4 | IC_Gain_10mv  | 0x04 | 10 mV gain. |
| 5 | IC_Gain_20mv  | 0x03 | 20 mV gain. |
| 6 | IC_Gain_50mv  | 0x02 | 50 mV gain. |
| 7 | IC_Gain_100mv | 0x00 | 100 mV gain. |
| 8 | IC_Gain_1v    | 0x0B | 1-volt gain. |
| 9 | IC_Gain_5v    | 0x08 | 5-volt gain. |

## 7.5. AmpRecording Constants
The following section defines the constants used with a recording containing signals received from an Amplifier. The Recording structure in the file differentiates between a SimRecording or AmpRecording (refer to Recording Type).

## 7.6. AmpChannelType
The following constants define the Channel Type constants based on their source module in the amplifier for an AmpRecording.

| # | Identifier | Hex Value | Description |
|---|------------|-----------|-------------|

| 1 | IC | 0x91 | Intra Cardiac Module Channel |
| 2 | ECG | 0x92 | ECG Module channel |
| 3 | NISO | 0x93 | NISO Channel |
| 4 | BP | 0x94 | BP channel |
| 5 | STIM_SRC_MON_FIXED | 0x95 | Stim source monitor fixed |
| 6 | STIM_IC_MON_VARIABLE | 0x96 | Stim source monitor variable |
| 7 | RESERVED | 0x97 | Reserved for internal use |

## 7.7. ECGGain
The following constants define the ECG Gain constants for an AmpRecording.

| # | Identifier | Hex Value | Description |
|---|------------|-----------|-------------|
| 1 | ECG_Gain_p5mv | 0x01 | 0.5 mv gain |
| 2 | ECG_Gain_1mv | 0x02 | 1 mv gain |
| 3 | ECG_Gain_2mv | 0x03 | 2 mv gain |
| 4 | ECG_Gain_5mv | 0x04 | 5 mv gain |
| 5 | ECG_Gain_10mv | 0x05 | 10 mv gain |
| 6 | ECG_Gain_20mv | 0x06 | 20 mv gain |
| 7 | ECG_Gain_50mv | 0x07 | 50 mv gain |
| 8 | ECG_Gain_1mv_ADC_Count | 0x08 | 1 mv ADC count |
| 9 | ECG_Gain_1v | 0x09 | 1-volt gain |

## 7.8. ICGain
The following constants define the IC Channel Gain constants for an AmpRecording.

| # | Identifier | Hex Value | Description |
|---|------------|-----------|-------------|
| 1 | IC_Gain_1mv | 0x01 | 1 mv gain |
| 2 | IC_Gain_2mv | 0x02 | 2 mv gain |
| 3 | IC_Gain_5mv | 0x03 | 5 mv gain |
| 4 | IC_Gain_10mv | 0x04 | 10 mv gain |
| 5 | IC_Gain_20mv | 0x05 | 20 mv gain |
| 6 | IC_Gain_50mv | 0x06 | 50 mv gain |
| 7 | IC_Gain_100mv | 0x07 | 100 mv gain |
| 8 | IC_Gain_1mv_ADC_Count | 0x08 | 1 mv ADC count |
| 9 | IC_Gain_1v | 0x09 | 1-volt gain |

## 7.9. BPGain
The following constants define the BP Channel Gain constants for an AmpRecording.

| # | Identifier | Hex Value | Description |
|---|------------|-----------|-------------|

| 1 | BP_Gain_10mm | 0x01 | 1 mv gain |
| 2 | BP_Gain_20mm | 0x02 | 2 mv gain |
| 3 | BP_Gain_40mm | 0x03 | 5 mv gain |
| 4 | BP_Gain_100mm | 0x04 | 10 mv gain |
| 5 | BP_Gain_200mm | 0x05 | 20 mv gain |
| 6 | BP_Gain_400mm | 0x06 | 50 mv gain |
| 7 | BP_Gain_800mm | 0x07 | 100 mv gain |
| 8 | BP_Gain_1mv_ADC_Count | 0x08 | 1 mv ADC count |

## 7.10. Scroll Rate Constants
The following table defines the scroll rate constants used in a Page (refer to Page).

| # | Identifier | Hex Value (32-bit signed) | Description |
|---|------------|---------------------------|-------------|
| 1 | ScrollRate_Unspecified | 0xFFFFFFFF | Unspecified scroll rate (-1 in signed 32-bit integer) |
| 2 | ScrollRate_1600mm | 0x00000000 | 1600 mm/sec |
| 3 | ScrollRate_1200mm | 0x00000001 | 1200 mm/sec |
| 4 | ScrollRate_800mm | 0x00000002 | 800 mm/sec |
| 5 | ScrollRate_400mm | 0x00000003 | 400 mm/sec |
| 6 | ScrollRate_200mm | 0x00000004 | 200 mm/sec |
| 7 | ScrollRate_100mm | 0x00000005 | 100 mm/sec |
| 8 | ScrollRate_67mm | 0x00000006 | 67 mm/sec |
| 9 | ScrollRate_50mm | 0x00000007 | 50 mm/sec |
| 10 | ScrollRate_40mm | 0x00000008 | 40 mm/sec |
| 11 | ScrollRate_33mm | 0x00000009 | 33 mm/sec |
| 12 | ScrollRate_25mm | 0x0000000A | 25 mm/sec |
| 13 | ScrollRate_20mm | 0x0000000B | 20 mm/sec |
| 14 | ScrollRate_13mm | 0x0000000C | 13 mm/sec |
| 15 | ScrollRate_6mm | 0x0000000D | 6 mm/sec |
| 16 | ScrollRate_3mm | 0x0000000E | 3 mm/sec |
| 17 | ScrollRate_1mm | 0x0000000F | 1 mm/sec |

## 7.11. Channel Scale Constants
The following table defines the scale constants used in a ChannelDisplayInfo (refer to ChannelDisplayInfo).

| # | Identifier | Hex Value (32-bit signed) | Description |
|---|------------|---------------------------|-------------|
| 1 | Scale1x | 0xFFFFFFF6 | -10 in 32-bit signed integer |
| 2 | Scale2x | 0xFFFFFFF7 | -9 in 32-bit signed integer |
| 3 | Scale4x | 0xFFFFFFF8 | -8 in 32-bit signed integer |

| 4 | Scale8x | 0xFFFFFFF9 | -7 in 32-bit signed integer |
| 5 | Scale16x | 0xFFFFFFFA | -6 in 32-bit signed integer |
| 6 | Scale32x | 0xFFFFFFFB | -5 in 32-bit signed integer |
| 7 | Scale64x | 0xFFFFFFFC | -4 in 32-bit signed integer |
| 8 | Scale128x | 0xFFFFFFFD | -3 in 32-bit signed integer |
| 9 | Scale256x | 0xFFFFFFFE | -2 in 32-bit signed integer |
| 10 | Scale512x | 0xFFFFFFFF | -1 in 32-bit signed integer |
| 11 | Scale1024x | 0x00000000 | 0 in 32-bit signed integer |
| 12 | Scale2048x | 0x00000001 | 1 in 32-bit signed integer |
| 13 | Scale4096x | 0x00000002 | 2 in 32-bit signed integer |

## 7.12. Packet Types
The following table defines the Packet Type identifiers and their hex values. These packet types appear in the PacketHeader.PacketType of the Generic Packet Structure.

Note: All packets in the LabSystem PRO recording file except the FileHeader packet are wrapped inside a Generic Packet Structure with a header and a data part.

| # | Identifier | Hex Value | Description |
|---|------------|-----------|-------------|
| 1 | FileHeader | 0x00 | FileHeader is the first packet in the recording file. Its purpose is to identify the file format version. |
| 2 | Recording | 0x08 | Recording packet type contains the properties of the recording in the file. |
| 3 | Page | 0x09 | Page packet type contains the properties of a Page in the recording file. |
| 4 | Data | 0x0E | The Data packet contains the encoded waveform samples of ECG/BP/IC signals. |
| 5 | Channel | 0x0A | The Channel packet contains the properties of a Channel in the file. |
| 6 | Master Index | 0x04 | Master Index is a special case of Index packet type. Master indices point to the Secondary indices. |
| 7 | Secondary Index (Index*) | 0x02 | Secondary Index is a special case of Index packet type. Secondary Index is a collection of Time Ranges mapped to corresponding File Offsets meant for a Packet Type. |
| 8 | TOC | 0x03 | TOC is the second last packet in the recording file. It is a table of contents for Master Indices of different packet types. |
| 9 | Trailer | 0x01 | A Trailer packet marks the end of the recording file, and it also points to the TOC packet. |

* An Index is a collection of Time Ranges mapped to corresponding File Offsets meant for a Packet Type. In the recording file, there are two levels of indices: Master and Secondary. Master indices point to the Secondary indices. This structure is common to both types of indices.

## 8. Generic Packet Structure

All packets in the LabSystem PRO recording file except the FileHeader packet are wrapped inside a generic data packet with a header and a data part. The data part of the generic packet is read or interpreted differently based on the packet type specified in its header.

For example, if the PacketType in the header is TOC, the data part must be parsed into a TOC structure. If the PacketType is Recording, the data part must be parsed into a Recording structure, and so on.

Members of a generic packet structure are:
- PacketHeader
- PacketData

Figure: Generic packet structure with PacketHeader and PacketData; sidebar lists packet types (FileHeader, Recording, Page, Data, Channel, Index, TOC, Trailer).

### 8.1. PacketHeader

This is the header part of the generic packet structure.
- Size: 8 bytes

### 8.1. PacketHeader

- Size: 8 bytes

| # | Data Type | Member Name | Byte Offset | Size (bytes) | Description |
|---|-----------|-------------|-------------|--------------|-------------|
| 1 | INT32 | PacketType | 0 | 4 | Packet type (any one constant value from Packet Types). |
| 2 | INT32 | PacketSize | 4 | 4 | Size of the binary data part that follows immediately after the generic packet header. |

### 8.2. PacketData

This is the data part of the generic packet structure.
- Size: Variable

| # | Data Type | Member Name | Description |
|---|-----------|-------------|-------------|
| 1 | BYTE […] | Data | Binary data of variable size that follows immediately after a generic packet header. Its size is given by the PacketHeader.PacketSize field. |

## 9. Structure of Packet Types

The following section shows the structure of all packet types contained in the file.

Note: All the recording file packets except the FileHeader are wrapped in the data part of the Generic Packet Structure. The data part (PacketData) must be parsed into the structures described below to interpret the contents of the data part correctly.

### 9.1. FileHeader

FileHeader packet type is the first packet in the recording file. Its purpose is to identify the file format version.
- Size: 16 bytes
- File Offset: 0
- Multiplicity: 1

| # | Data Type | Member Name | Description |
|---|-----------|-------------|-------------|
| 1 | INT16 (8) | Version | An array of INT16 with eight elements in it. If Version[4] is 0x03 and Version[5] is 0x5045, the file format version is recognized as v3.0. |

### 9.2. Recording

Recording packet type contains the properties of the recording data in the file.
- Size: 32 bytes
- File Offset: Provided by the Offset field of a Secondary Index (Index) meant for Recording packet type (refer to Packet Types).

- Multiplicity: 2

Note: Due to the way data gets recorded, two Recording objects get stored in the file. Only the last one pointed to by the Secondary Index contains valid information.

| # | Data Type | Member Name | Byte Offset | Size (bytes) | Description |
|---|-----------|-------------|-------------|--------------|-------------|
| 1 | UINT32 | NumBytes | 0 | 4 | Number of bytes in this structure. |
| 2 | INT32 | RecID | 4 | 4 | Recording identifier. |
| 3 | FILETIME | Time | 8 | 8 | Time of first sample. |
| 4 | INT32 | Type | 16 | 4 | Type of the recording (refer to Recording Type). |
| 5 | INT32 | SampleRate | 20 | 4 | Samples per second. |
| 6 | INT32 | ChannelCount | 24 | 4 | Number of Channel records. |
| 7 | INT32 | PageCount | 28 | 4 | Number of Page records. |

### 9.3. Page

Page packet type contains the properties of a Page in the recording file.
- Size: Variable
- File Offset: Provided by the Offset field of a Secondary Index (Index) meant for Page packet type (refer to Packet Types).
- Multiplicity: 1 to Recording.PageCount

| # | Data Type | Member Name | Byte Offset | Size (bytes) | Description |
|---|-----------|-------------|-------------|--------------|-------------|
| 1 | UINT32 | NumBytes | 0 | 4 | Number of bytes in the structure. |
| 2 | INT32 | Reserved | 4 | 4 | Reserved for internal use. |
| 3 | INT32 | ScrollRate | 8 | 4 | Default scroll-rate of the Page. |
| 4 | INT32 | NumChannels | 12 | 4 | Number of channels in this Page. |
| 5 | INT32 | OffsetChannelDispInfo | 16 | 4 | Byte Offset of first ChannelDisplayInfo structure, which follows the Page object. Byte Offset is relative to the beginning of this packet. |
| 6 | INT32 | NameLength | 20 | 4 | Number of characters in the PageName. |
| 7 | WCHAR [...] | PageName | 24 | Variable | A null-terminated Unicode string having the name of this Page. (Uniquely identified — two Pages cannot have the same name.) |

## 9.4. ChannelDisplayInfo

ChannelDisplayInfo structure contains the visual properties of a Channel in a Page. These structures immediately follow a Page packet and are associated with the same Page packet.

- Size: 56 bytes
- File Offset: Relative to beginning of Page structure. Byte Offset is provided by Page.OffsetChannelDispInfo.
- Multiplicity: 1 to Page.NumChannels

| # | Data Type | Member Name | Byte Offset | Size (bytes) | Description |
|---|-----------|-------------|-------------|--------------|-------------|
| 1 | INT32 | ChannelIndex | 0 | 4 | Index of the channel in configuration (uniquely identified — two channels cannot have the same ChannelIndex). |
| 2 | UINT32 | Color | 4 | 4 | Color used to draw the sample data. (The RGB values are specified in the format 0x00bbggrr — refer to Color Values.) |
| 3 | INT32 | Scale | 8 | 4 | Scale factor for each sample data point in the Channel. All sample values are multiplied with 2^Scale to achieve scaled values. |
| 4 | BYTE (4) | padding | 12 | 4 | 4-byte padding. |
| 5 | DOUBLE | YPosition | 16 | 8 | Y position of baseline as a percentage of window height. |
| 6 | BYTE | PressureFlag | 24 | 1 | Flag indicating if this is a pressure channel or not. |
| 7 | BYTE (3) | Reserved | 25 | 3 | Reserved for internal use. |
| 8 | INT32 | MinBPRange | 28 | 4 | BP ruler’s min value in mmHg. |
| 9 | INT32 | MaxBPRange | 32 | 4 | BP ruler’s max value in mmHg. |
| 10 | INT32 | BPRulerHeight | 36 | 4 | BP ruler’s height in pixels. |
| 11 | INT32 | BPOffset | 40 | 4 | Pixel offset for BP Display. |
| 12 | INT16 | Clip | 44 | 4 | Clipping sample value. |
| 13 | INT32 | Reserved | 48 | 4 | Reserved for internal use. |
| 14 | BYTE (4) | padding | 52 | 4 | 4-byte padding. |

## 9.5. Channel

The Channel packet contains the properties of a Channel in the file.

- Size: Variable
- File Offset: Provided by Offset field of Secondary Index (Index) meant for Channel Packet Type (refer to Packet Types).
- Multiplicity: 1 to Recording.ChannelCount

| # | Data Type | Member Name | Byte Offset | Size (bytes) | Description |
|---|-----------|-------------|-------------|--------------|-------------|
| 1 | INT32 | NumBytes | 0 | 4 | Number of bytes in the structure. |
| 2 | INT32 | Reserved | 4 | 4 | Reserved for internal use. |

| 3 | INT32 | DataOffset | 8 | 4 | An offset of this channel’s sample point in a Data packet. |
| 4 | INT32 | ChannelIndex | 12 | 4 | Index of the channel in configuration (uniquely identified – two channels cannot have the same ChannelIndex). |
| 5 | INT32 | ChannelType | 16 | 4 | Type of the channel (ECG, IC etc.) (refer to SimChannelType, AmpChannelType). |
| 6 | UINT32 | Flags | 20 | 4 | Internal flags. |
| 7 | INT32 | NameLength | 24 | 4 | Number of characters in the ChannelName. |
| 8 | INT32 | Reserved | 28 | 4 | Reserved for internal use. |
| 9 | CHANNEL_PROPERTIES | Properties | 32 | Variable | Channel properties (see below). Implementation note: this can be implemented as a C++ union. |
| 10 | WCHAR (10) | ChannelName | Variable | 20 | Null-terminated Unicode character array with ten elements that contain the name of the channel. Note: If the value of NameLength is 10, ChannelName will not be null-terminated; otherwise, if size allows, it will be null-terminated. Always use the number of characters specified in NameLength. |
| 11 | BYTE [...] | Reserved | Variable | Variable | Reserved for internal use. |

### 9.5.1. CHANNEL_PROPERTIES
CHANNEL_PROPERTIES is a variable structure containing five sub-structures (listed below) as members. This can be represented by a C++ union or any other equivalent form containing the following structures:
- IC_ATTRIB
- ECG_ATTRIB
- ECG_BP_ATTRIB
- HLIT_ATTRIB
- AMP_ATTRIB

Based on the ChannelType field/member, it can be determined which union structure gets populated/allocated.
- Size: Variable (depends on the largest sub-structure that gets allocated below).

#### 9.5.1.1. IC_ATTRIB
IC_ATTRIB structure provides the intra-cardiac (IC) channel attributes depending on the ChannelType (refer to ChannelType in Channel).
- Size: 20 bytes

| # | Data Type | Member Name | Byte Offset | Size (bytes) | Description |
|---|-----------|-------------|-------------|--------------|-------------|
| 1 | UINT32 | Gain | 0 | 4 | Gain factor. |

| 2 | UINT32 | HighFreq | 4 | 4 | High frequency filter (low pass). |
| 3 | UINT32 | LowFreq | 8 | 4 | Low frequency filter (high pass). |
| 4 | UINT32 | PosElectrode | 12 | 4 | Positive electrode value. |
| 5 | UINT32 | NegElectrode | 16 | 4 | Negative electrode value. |

For SimRecording (refer to SimRecording Constants), the following SimChannelType values use IC_ATTRIB members:
- SimChannelType.IC
- SimChannelType.AIC

For AmpRecording (refer to AmpRecording Constants), the following AmpChannelType values use IC_ATTRIB members:
- AmpChannelType.IC
- AmpChannelType.STIM_IC_MON_VARIABLE

Note:
- For AmpChannelType.STIM_SRC_MON_FIXED, use a fixed gain of 2000 (equivalent to ±1 volt).
- For AmpChannelType.NISO, use a fixed gain of 10000 (equivalent to ±5 volts).

#### 9.5.1.2. ECG_ATTRIB
ECG_ATTRIB structure provides the ECG channel attributes depending on the ChannelType (refer to ChannelType in Channel).
- Size: 20 bytes

| # | Data Type | Member Name | Byte Offset | Size (bytes) | Description |
|---|-----------|-------------|-------------|--------------|-------------|
| 1 | UINT32 | Gain | 0 | 4 | Gain factor. |
| 2 | UINT32 | HighFreq | 4 | 4 | High frequency filter (low pass). |
| 3 | UINT32 | LowFreq | 8 | 4 | Low frequency filter (high pass). |
| 4 | UINT32 | Notch | 12 | 4 | Notch filter value. |
| 5 | UINT32 | Reserved | 16 | 4 | Reserved for internal use. |

For SimRecording (refer to SimRecording Constants), the following SimChannelType values use ECG_ATTRIB members:
- SimChannelType.ECG
- SimChannelType.ECG_PLUS
- SimChannelType.VLEAD

For AmpRecording (refer to AmpRecording Constants), the following AmpChannelType values use ECG_ATTRIB members:
- AmpChannelType.ECG

#### 9.5.1.3. ECG_BP_ATTRIB
ECG_BP_ATTRIB structure provides the pressure channel (BP) attributes depending on the ChannelType (refer to ChannelType in Channel).
- Size: 32 bytes

| # | Data Type | Member Name | Byte Offset | Size (bytes) | Description |
|---|-----------|-------------|-------------|--------------|-------------|
| 1 | UINT32 | Gain | 0 | 4 | Gain factor. |
| 2 | UINT32 | HighFreq | 4 | 4 | High frequency filter (low pass). |
| 3 | INT32 (6) | Reserved | 8 | 24 | Reserved for internal use. |

For SimRecording (refer to SimRecording Constants), the following SimChannelType values use ECG_BP_ATTRIB members:
- SimChannelType.ECG_BP
- SimChannelType.ECG_PLUS_BP
- SimChannelType.VLEAD_BP

For AmpRecording (refer to AmpRecording Constants), the following AmpChannelType values use ECG_BP_ATTRIB members:
- AmpChannelType.BP

#### 9.5.1.4. HLII_ATTRIB
HLII_ATTRIB structure provides the High-Level Isolated Input (HLII) channel attributes depending on the ChannelType (refer to ChannelType in Channel).
- Size: 8 bytes

| # | Data Type | Member Name | Byte Offset | Size (bytes) | Description |
|---|-----------|-------------|-------------|--------------|-------------|
| 1 | UINT32 | Gain | 0 | 4 | Gain factor. |
| 2 | UINT32 | HighFreq | 4 | 4 | High frequency filter (low pass). |

For SimRecording (refer to SimRecording Constants), the following SimChannelType values use HLII_ATTRIB members:
- SimChannelType.HLII

AmpRecording (refer to AmpRecording Constants) does not use HLII_ATTRIB members.

#### 9.5.1.5. AMP_ATTRIB
AMP_ATTRIB structure provides the amplifier channel attributes depending on whether a channel is an AmpRecording channel (refer to ChannelType in Channel).
- Size: 24 bytes

| # | Data Type | Member Name | Byte Offset | Size (bytes) | Description |
|---|-----------|-------------|-------------|--------------|-------------|
| 1 | UINT16 | NegElectrode | 0 | 2 | Negative electrode value. |
| 2 | UINT16 | PosElectrode | 2 | 2 | Positive electrode value. |
| 3 | UINT8 | LowFreq | 4 | 1 | Low frequency filter (high pass). |
| 4 | UINT8 | HighFreq | 5 | 1 | High frequency filter (low pass). |
| 5 | UINT8 | Notch | 6 | 1 | Notch filter value. |
| 6 | UINT8 | Gain | 7 | 1 | Gain factor. |
| 7 | UINT32 (2) | Reserved | 8 | 8 | Reserved for internal use. |
| 8 | INT16 (3) | Reserved | 16 | 6 | Reserved for internal use. |
| 9 | INT8 (2) | Reserved | 22 | 2 | Reserved for internal use. |

Note: Only AmpRecording (refer to AmpRecording Constants) uses AMP_ATTRIB members.

### 9.6. Data
The Data packet contains the decoded waveform samples of ECG/BP/IC signals.
- Size: Variable (depends on Recording.SampleRate, Recording.ChannelCount)
- File Offset: Provided by Offset field of Secondary Index (Index) meant for Data Packet Type (refer to Packet Types).
- Multiplicity: 1 to N (N is given by the Secondary Index element count)

| # | Data Type | Member Name | Byte Offset | Size (bytes) | Description |
|---|-----------|-------------|-------------|--------------|-------------|
| 1 | INT32 | NumChannels | 0 | 4 | Number of channels for which there is data in this packet. |
| 2 | INT32 | NumSamples | 4 | 4 | Number of samples in each channel. |
| 3 | UINT32 | CompType | 8 | 4 | Compression type (0x04 means 16‑bit, 0x07 means 12‑bit). |
| 4 | INT32 | NumSampleBytes | 12 | 4 | Number of bytes of sample data (size of DataSamples in bytes). |
| 5 | INT16 [...] | DataSamples | 16 | Variable | Encoded samples of type INT16; size in bytes is given by NumSampleBytes. |

Additional notes:
- Total number of samples in the data packet is computed by: TotalSamples = NumChannels x NumSamples.
- Due to the encoding used, NumSampleBytes / sizeof(INT16) may not give the correct number of samples. Refer to “Interpretation of the decoded data buffer” for additional details.

### 9.7. Index
An Index is a collection of Time Ranges mapped to corresponding File Offsets meant for a Packet Type. In the recording file, there are two levels of indices: Master and Secondary. Master indices point to the Secondary indices. This structure is common to both types of indices.

A Master and Secondary index packet is identified using the Generic Packet Structure (the PacketHeader.PacketType).
- Size: Variable
- File Offset:
  - If the Index is a Master: File Offset is provided by TOC.TocElement.Offset.
  - If the Index is a Secondary: File Offset is provided by Master Index.IndexElement.Offset.
- Multiplicity: 1 to 8 (upper limit includes 4 Master Indices and 4 Secondary Indices)

| # | Data Type | Member Name | Byte Offset | Size (bytes) | Description |
|---|-----------|-------------|-------------|--------------|-------------|
| 1 | INT32 | Type | 0 | 4 | Type of the packet this Index is meant for (refer to Packet Types). Possible values: Recording, Page, Data, Channel. |
| 2 | INT32 | NumElements | 4 | 4 | Number of elements in the IndexElement array that follows. |
| 3 | IndexElement [...] | Elements | 8 | Variable | Elements of the Index. Size of Elements is NumElements × 12 bytes. |

### 9.7.1. IndexElement
Elements of an Index packet.
- Size: 12 bytes
- Multiplicity: 0 to NumElements

| # | Data Type | Member Name | Byte Offset | Size (bytes) | Description |
|---|-----------|-------------|-------------|--------------|-------------|
| 1 | Range | R | 0 | 8 | A Range in milliseconds if the Index is meant for a Data packet. Otherwise, it can represent a sequence or counter (refer to Range and the table below for examples). |
| 2 | UINT32 | Offset | 8 | 4 | File Offset of the packet this IndexElement points to. If it is a Master Index, it points to a Secondary Index meant for the same Packet Type. If it is a Secondary Index, it points to the structure of that Packet Type. |

#### 9.7.1.1. Number of IndexElements and Range per Index Type
The following table gives the number of IndexElement entries and examples of the Range R values for each Index Type.

| # | Index Type | Number of elements | Examples of Range – R |
|---|------------|--------------------|------------------------|
| 1 | Master Index – Recording | 1 | (0, 2) |
| 2 | Secondary Index – Recording | 2 | (0, 1), (1, 2) |
| 3 | Master Index – Page | 1 | (0, 5) |
| 4 | Secondary Index – Page | 1 to Recording.PageCount | (0, 1), (1, 2) ... (N-1, N); where N is Recording.PageCount. |
| 5 | Master Index – Data | 1 to N (N depends on recording length and Data packet time range) | (0, 196608), (196608, 393216), ... (for a recording with 21 channels and 1 kHz Sample Rate). |
| 6 | Secondary Index – Data | 1 to N (N depends on recording length and Data packet time range) | (0, 768), (768, 1536), ... (for a recording with 21 channels and 1 kHz Sample Rate). |

| 7 | Master Index – Channel | 1 | (0, 21) for a recording with 21 channels. |
| 8 | Secondary Index – Channel | 1 to N, where N is Recording.ChannelCount | (0, 1), (1, 2) ... (N-1, N); where N is Recording.ChannelCount. |

## 9.8. TOC
The TOC (Table of Contents) is the second last packet in the recording file. It is a table of contents for Master Indices of different packet types (see Packet Types).
- Size: Variable
- File Offset: Provided by Trailer.TocOffset
- Multiplicity: 1

| # | Data Type | Member Name | Byte Offset | Size (bytes) | Description |
|---|-----------|-------------|-------------|--------------|-------------|
| 1 | UINT32 | NumElements | 0 | 4 | Number of elements in the TocElement array that follows. |
| 2 | TocElement [...] | Elements | 4 | Variable | The size of Elements is NumElements × 8 bytes. |

### 9.8.1.1. TocElement
Elements of a TOC packet.
- Size: 8 bytes
- Multiplicity: 0 to NumElements

| # | Data Type | Member Name | Byte Offset | Size (bytes) | Description |
|---|-----------|-------------|-------------|--------------|-------------|
| 1 | UINT32 | Type | 0 | 4 | Type of the packet this TocElement is meant for (refer to Packet Types). Possible values: Recording, Page, Data, Channel. |
| 2 | UINT32 | Offset | 4 | 4 | File Offset of the Master Index meant for that Packet Type. |

## 9.9. Trailer
A Trailer packet marks the end of the recording file, and it points to the TOC packet. It also provides the total Time Range of the data contained in the file.
- Size: 12 bytes
- File Offset: FileLength – 20
  - The value 20 is computed using SizeOf(PacketHeader) + SizeOf(Trailer).
- Multiplicity: 1

| # | Data Type | Member Name | Byte Offset | Size (bytes) | Description |

| 1 | Range | R | 0 | 8 | Total Time Range of recording data in milliseconds (refer to Range). |
| 2 | UINT32 | TocOffset | 8 | 4 | File Offset of the TOC packet. |

## 10. Flow Chart — Reading Recording File

The flow chart in this section shows the major actions required to successfully read a LabSystem PRO recording file. Figure 4 illustrates the high-level process. The table below describes these steps in detail in a linear, implementation-friendly form.

Figure: Flow chart showing major steps in reading the file.

### 10.1. Step-by-step description

1. Open file
   - Open the file and prepare it for reading.

2. Read File Header
   - Read the file header into the structure array Version (see FileHeader).
   - Validate the file format version:
     - Check the 5th and 6th items in Version and compare with:
       - Version[4] = 0x03
       - Version[5] = 0x5045
     - If both match, the file format version is v3.0.

3. Read Trailer Packet
   - Seek Trailer packet at the end of file:
     - Find the beginning of the Trailer by seeking from the end of the file, for example:
       - TrailerOffset = FileLength − (8 + 12) (refer to Size in PacketHeader, Trailer).
     - Read the generic packet header and data part.
     - Interpret the data part as a Trailer structure.
   - Get offset of TOC packet:
     - Obtain the TocOffset field from the Trailer packet (see Trailer).

4. Read TOC packet
   - Seek the TocOffset file offset and read the generic packet header and data part.
   - Read all TOC elements for different packet types:
     - Based on TOC.NumElements (TOC), read all TOC elements (TocElement).
     - This generally yields four TOC element types, one for each packet type: Recording, Page, Channel, Data.

5. Read master index for Recording
   - Get TocElement.Offset from the TocElement for the Recording packet type (see Packet Types).
   - Seek this TocElement.Offset (file offset) in the file.
   - Read the generic packet header (PacketHeader) and generic data part (PacketData) from this location.
   - Interpret the generic data into Index header (Index) and Index elements (IndexElement).
   - Note: There are generally two entries in the Indices for Recording; as a rule, the last one has the correct information.

6. Read secondary index for Recording
   - From the master index element above, get IndexElement.Offset (file offset) of the secondary index (see Index, IndexElement).
   - Seek this IndexElement.Offset for the secondary index.
   - Read the generic packet header (PacketHeader) and data part (PacketData) from this location.
   - Interpret the generic data into Index header (Index) and Index elements (IndexElement).

7. Read Recording structure
   - Iterate over the Index elements found above.
   - Choose the last index entry and get IndexElement.Offset from it.
   - Seek this IndexElement.Offset in the file.

### 7. Read Recording structure
- Read the generic packet header (PacketHeader) and data part (PacketData) from this location.
- Interpret the data part of the generic packet into a Recording structure (Recording).

### 8. Read master index for Page
- Get the file TocElement.Offset from the TocElement pertaining to Page packet type (Packet Types).
- Seek this TocElement.Offset (File Offset) in the file.
- Read the generic packet header (PacketHeader) and generic data part (PacketData) from this location.
- Interpret the generic data part into Index header structure (Index) and Index elements (IndexElement).

### 9. Read secondary index for Page
- Get the IndexElement.Offset (File Offset) of the secondary index from the master index element in the above step (refer to Index, IndexElement).
- Seek this IndexElement.Offset of the secondary index in the file.
- Read the generic packet header (PacketHeader) and data part (PacketData) from this location.
- Interpret the generic data part into Index header structure (Index) and Index elements (IndexElement).

### 10. Read Page structure
- Iterate over the Index elements (IndexElement) found in the above step.
- Get the value of IndexElement.Offset from each Index element.
- Seek this IndexElement.Offset from each Index element in the file.
- For each Index element, read the generic packet header (PacketHeader) and data part (PacketData) from this location.
- For each Index element, interpret the data part of the generic packet into a Page structure (Page).

### 11. Read Channel Display Info structure
- For each Page structure in the above step, seek Page.OffsetChannelDispInfo (Page) relative to the beginning of that Page structure in the file to find the location of the Channel Display Info structure (ChannelDisplayInfo).
- Interpret the binary data at this location into a Channel Display Info structure (ChannelDisplayInfo).

### 12. Read master index for Channel
- Get the file TocElement.Offset from the TocElement pertaining to Channel packet type (Packet Types).
- Seek this TocElement.Offset (File Offset) in the file.
- Read the generic packet header (PacketHeader) and generic data part (PacketData) from this location.
- Interpret the generic data part into Index header structure (Index) and Index elements (IndexElement).

### 13. Read secondary index for Channel
- Get the IndexElement.Offset (File Offset) of the secondary index from the master index element in the above step (refer to Index, IndexElement).
- Seek this IndexElement.Offset of the secondary index in the file.
- Read the generic packet header (PacketHeader) and data part (PacketData) from this location.
- Interpret the generic data part into Index header structure (Index) and Index elements (IndexElement).

### 14. Read Channel structure
- Iterate over the Index elements (IndexElement) found in the above step.
- Get the value of IndexElement.Offset from each Index element.
- Seek this IndexElement.Offset from each Index element in the file.

### 15. Read the master index for Data
- Get the file TocElement.Offset from the TocElement pertaining to Data packet type (Packet Types).
- Seek this TocElement.Offset (File Offset) in the file.
- Read the generic packet header (PacketHeader) and generic data part (PacketData) from this location.
- Interpret the generic data part into Index header structure (Index) and Index elements (IndexElement).

### 16. Read the secondary index for Data
- Get the IndexElement.Offset (File Offset) of the secondary index from the master index element in the above step (refer to Index, IndexElement).
- Seek this IndexElement.Offset of the secondary index in the file.
- Read the generic packet header (PacketHeader) and data part (PacketData) from this location.
- Interpret the generic data part into Index header structure (Index) and Index elements (IndexElement).

### 17. Read Data structure
- For a specific Range (begin, end), choose the Index element or elements whose Range R overlaps the requested interval.
- Get the value of IndexElement.Offset from each selected element.
- Seek this IndexElement.Offset from each selected Index element in the file.
- For each Index element, read the generic packet header (PacketHeader) and data part (PacketData) from this location.
- For each Index element, interpret the data part of the generic packet into a Data packet structure (Data).
- Total number of samples in the packet is given by: TotalSamples = Data.NumChannels × Data.NumSamples.

### 18. Decode Data Packet
- Call the decode function as provided in this document (Appendix: Data Packet Decoder), which will decode the samples from arithmetic 12-bit or 16-bit encoding into INT16 samples.

## 10.2. Summary algorithm — reading a recording file
The following high-level algorithm summarizes the steps required to read and decode a LabSystem PRO recording file (.rec). It is a compact version of the detailed step table in Section 10.1.

1. Open file and validate
   - Open the .rec file in binary mode.
   - Read the FileHeader at file offset 0 and confirm that the file format version is supported.
   - If the version is not supported, stop with an error.

2. Locate Trailer and TOC
   - Compute the Trailer location as: TrailerOffset = FileLength – (sizeof(PacketHeader) + sizeof(Trailer)).
   - Seek to TrailerOffset and read the generic packet header and Trailer.
   - From the Trailer, obtain the total recording Range and TocOffset.
   - Seek to TocOffset and read the generic packet header and TOC structure.

3. Build index maps for Recording, Page, Channel, and Data
- For each packet type you need (Recording, Page, Channel, Data):
  - In the TOC, locate the TocElement whose Type matches the desired packet type.
  - From TocElement.Offset, read the corresponding Master Index (generic packet header + Index + IndexElement[]).
  - For each IndexElement in the Master Index:
    - Use IndexElement.Offset to read the Secondary Index (generic packet header + Index + IndexElement[]).
  - Collect all IndexElement entries from the Secondary Index into an internal structure (for example, a list or map keyed by Range).

4. Read logical metadata objects
- Recording:
  - Using the Recording Secondary Index, read each Recording packet from its IndexElement.Offset.
  - Keep the final Recording entry (last in the index) as the active configuration (sample rate, channel count, page count, etc.).
- Pages:
  - Using the Page Secondary Index, read each Page packet from its IndexElement.Offset.
  - For each Page, use Page.OffsetChannelDispInfo (relative to the Page’s start) to read its array of ChannelDisplayInfo structures.
- Channels:
  - Using the Channel Secondary Index, read each Channel packet from its IndexElement.Offset.
  - For each Channel, interpret the CHANNEL_PROPERTIES union based on ChannelType (IC_ATTRIB, ECG_ATTRIB, ECG_BP_ATTRIB, HLI_ATTRIB, or AMP_ATTRIB).

5. Determine the requested time interval
- Decide which portion of the recording you want to read (for example, the entire Trailer.Range, or a smaller time window).
- Express this as a time range [BeginMs, EndMs] in milliseconds.

6. Locate Data packets for the requested time interval
- Use the Data Master Index to find which Master IndexElement.Range covers the requested interval.
- From that Master Index element, read the corresponding Data Secondary Index.
- In the Data Secondary Index, select all IndexElement entries whose Range overlaps [BeginMs, EndMs].
- For each such IndexElement, take IndexElement.Offset as the file offset of a Data packet to be read.

7. Read and decode Data packets
- For each selected Data packet:
  - Seek to IndexElement.Offset.
  - Read the generic packet header and the Data structure (NumChannels, NumSamples, CompType, NumSampleBytes, and DataSamples).
  - Based on CompType, call the appropriate decoder (for example, 16-bit or 12-bit decode) to convert DataSamples into a flat array of INT16 sample values.
  - Compute the total sample count from the decoding process (do not rely only on NumSampleBytes / sizeof(INT16)).

8. De-interleave and scale channel samples

- Use NumChannels and NumSamples to interpret the decoded sample array, which is interleaved per sample across channels:
  - ch0_s0, ch1_s0, ..., chN_s0, ch0_s1, ch1_s1, ..., chN_s1, ...
- De-interleave this array into per-channel arrays of length NumSamples.
- For each channel, use the corresponding Channel, CHANNEL_PROPERTIES, and ChannelDisplayInfo to:
  - Apply gain and scale (for example, using Gain and Scale), and
  - Convert raw values to engineering units (for example, millivolts or mmHg).

9. Produce output (export or visualize)
- Combine the per-channel time series with timestamps (derived from the Data packet’s time Range and Recording.SampleRate).
- Export the data to the desired format (for example, CSV, JSON, or a proprietary format), or
- Feed the data into visualization or analysis routines (for example, plotting waveforms, computing intervals, or other measurements).

This summary algorithm can be implemented in any language that supports binary file I/O. The exact data structures and container types may differ, but the logical sequence of steps remains the same.

## 10.3. Implementation notes

The following notes are intended to help developers implement the steps in Section 10.1 more easily and consistently.

1) Version validation and unsupported formats
- In Step 2, after checking Version[4] and Version[5] against 0x03 and 0x5045, explicitly decide the behavior for unsupported versions:
  - Recommended behavior:
    - Log a clear error: “Unsupported recording file version.”
    - Stop processing and do not attempt to decode data.
- Optionally, utilities may support multiple versions if the format evolves, but in that case each supported combination of Version[] values should be documented.

2) Handling missing or corrupt structures
- If the Trailer cannot be read at the expected position (Step 4), or if the PacketHeader.PacketType there does not match Trailer, treat the file as corrupt or incomplete.
- If TocOffset points to an invalid packet (Step 5), or if the TOC packet is missing or inconsistent, the utility should stop and report that the file cannot be indexed reliably.
- If any Master Index or Secondary Index required for Recording, Page, Channel, or Data is missing or malformed, it is strongly recommended to stop rather than guessing offsets.

3) Caching index contents in memory
- After reading all Master and Secondary indices (Steps 6–7, 9–10, 13–14, 16–17), it is typically more efficient to store these in memory as:
  - A list or array of IndexElement entries for each packet type, or
  - A map keyed by either:
    - Time Range (for Data), or
    - Sequence ranges (for Recording, Page, Channel).
- This avoids repeated file seeking back into the index packets.

4) Choosing the correct Recording
- In Steps 6–8, the document notes that only the last Recording entry is guaranteed to contain valid information.

- When implementing the utility, explicitly:
  - Track all Recording entries (if needed for debugging).
  - Use the one that appears last in the Secondary Index as the active Recording configuration (sample rate, number of pages, number of channels, etc.).

5. Selecting Data packets for a given time range
- In Steps 18–19, “For a specific Range (begin, end)” refers to a time range in milliseconds.
- A practical algorithm:
  - Represent the requested interval as [BeginMs, EndMs].
  - For each Data IndexElement, check if its range overlaps this interval (for example, R.End > BeginMs and R.Begin < EndMs).
  - Only read and decode Data packets for overlapping IndexElement entries.
- This avoids reading the entire file when only a portion of the recording is needed.

6. Error handling when no Data packets match
- If no IndexElement is found whose range overlaps the requested interval, the utility should:
  - Return an empty result set for that time range, and/or
  - Show a clear message such as “No data found in the requested time interval.”

7. Logging and diagnostics
- For maintainability, log key decisions:
  - File format version and whether it is supported.
  - Trailer and TOC offsets read from the file.
  - Number of Recording, Page, Channel, and Data IndexElements discovered.
  - Time ranges of Data packets selected for decoding.
- This makes it easier to debug mismatches between different implementations of the reader.

8. Decoding and de-interleaving
- Step 19 refers to the decode function defined later in the document (Data Packet Decoder). A utility should:
  - Wrap this decoding in a single function that accepts CompType, NumSampleBytes, and a pointer/buffer of the encoded samples.
  - Perform de-interleaving immediately after decoding, using NumChannels and NumSamples, to produce per-channel arrays ready for scaling.
- Keep in mind that NumSampleBytes / sizeof(INT16) does not necessarily equal NumChannels × NumSamples due to the compression format.

## Appendix: Hex view of Recording
The following hex view shows sections of a recording file and locations of some of the structures identified manually using the Trailer, TOC, Master Indices, and Secondary Indices. In the annotated hex view, the following regions are marked:
- Master Index for Recording
- TOC (Table of Contents)
- Trailer
- Master Index for Page
- Secondary Index for Page
- Secondary Index for Recording
- Page + Channel Display Info Header

## Appendix: Hex view of Recording

These labels illustrate how the logical structures described in this document (Trailer, TOC, Master Index, Secondary Index, and Page + Channel Display Info) map onto actual byte ranges in the recording file. The figure is intended as a visual aid when debugging or manually inspecting a .rec file with a hex editor.

Figure: Annotated hex dump showing byte ranges for Header; Page + Channel Display Info; Secondary Index for Recording; Secondary Index for Page; Master Index for Recording; TOC; Master Index for Page; and Trailer.

## 12. Recommendation for Making Recording File Reader

The following section outlines suggestions that may be helpful when implementing a utility for reading the recording file format.

### 12.1. Programming Language

It is recommended to implement the file reader in C++ because:
- The file format uses complex structures (for example, unions and variable-length data).
- C++ provides direct control over memory layout, struct packing, and low-level binary I/O.

However, the recording file format is language-agnostic. The reader can be implemented in any language that can:
- Read binary data from a file.
- Interpret values in little-endian format.
- Represent the structures described in this document.

Examples of possible alternatives:
- C# — using BinaryReader, explicit little-endian handling, and strongly typed classes.
- Java — using ByteBuffer with little-endian order and classes for each packet type.
- Python — using the struct module (with "<" format characters) and classes/dataclasses for packet definitions.

### 12.2. Choosing Data Structures

The LabSystem PRO recording file contains complex structures such as:
- Indices (Master and Secondary).
- Page and ChannelDisplayInfo.
- Channel and CHANNEL_PROPERTIES.
- Data packets.

To manage these efficiently in memory, consider the following:

1. Collections of records
   - Use dynamic arrays or lists for collections of Pages, Channels, and Data packets.
   - In C++, `std::vector` is a convenient choice; in other languages use lists, arrays, or equivalent dynamic containers.

2. Index structures
   - Index structures map a Range (time range or sequence range) to a File Offset.
   - Suitable in-memory representations include:
     - In C++: `std::map<Range, UINT32>` or `std::vector<IndexElement>` plus search logic.
     - In C#: `SortedList<Range, uint>` or `SortedDictionary<Range, uint>` with a custom comparer.
     - In Java: `TreeMap<Range, Long>` with a comparator.
   - These containers allow efficient lookup of the IndexElement whose Range overlaps a requested time interval.

3. Keyed lookup for channels and pages
   - Channels can be stored in a dictionary keyed by `ChannelIndex`.
   - Pages can be stored in a list or dictionary keyed by either page index or page name.

4. Range comparison

### Range comparison
- For searching Data Index Elements using an arbitrary Range, a custom comparator or comparison function is needed.
- In C++, this is typically implemented as a comparator class or function object that compares two Range values.
- In other languages, use a custom comparer or comparator that can be passed to sorted collections.

### Data structures

| # | Structure | Implementation in C++ | Description |
| --- | --- | --- | --- |
| 1 | Channel | Struct with Unions | A Channel structure contains sub-structures that share the same allocation space. This can be best implemented with C++ Unions. If a Union type is not available, sequentially read the binary data and interpret the contents conditionally based on the Channel.ChannelType field. |
| 2 | TOC Elements (TocElement) | `vector<TocElement>` | An array data type or equivalent for holding TocElement entries. |
| 3 | Index Elements (IndexElement) | `map<Range, UINT32>` | A map, C# Dictionary data type, or equivalent for holding IndexElement entries. |
| 4 | Data Index Elements (IndexElement), (refer to Range) | `map<Range, UINT32, CCompareLower>` | `class CCompareLower : public std::binary_function<Range, Range, bool>`. You might need the ability to search Data Index Elements using an arbitrary Range object. For this task, in C++, a comparator function can be used, which can locate a single Range item based on the search. In C#, you can use binary search on a `SortedList<Key, Value>`, or a `SortedSet` with a custom Comparer. |
| 5 | Collection of Pages (Page) | `map<std::wstring, Page>` | A collection of Page objects can be implemented by using `Page.PageName` as the key in a C++ map with Page objects as value. Similarly, in C#, a Dictionary can be used, keeping the Page structure as value. |
| 6 | Collection of Channel Display Info (ChannelDisplayInfo) | `map<std::wstring, vector<ChannelDisplayInfo>>` | A collection of Channel Display Info objects can be implemented by using `Page.PageName` as the key in a C++ map with a `vector<ChannelDisplayInfo>` objects. In C#, a Dictionary type with `Page.PageName` as the key and ChannelDisplayInfo objects as value. |

### Additional implementation notes
The following notes provide extra guidance when using the data structures above:
1. Channel with unions
   - If your implementation language does not support C++-style unions:

- 1. Channel with unions (continued)
  - Read the raw bytes for `CHANNEL_PROPERTIES` into a buffer.
  - Interpret the buffer based on `Channel.ChannelType` (for example, cast/deserialize to `IC_ATTRIB`, `ECG_ATTRIB`, `ECG_BP_ATTRIB`, `HILIT_ATTRIB`, or `AMP_ATTRIB`).
  - It can be useful to define a common wrapper class or struct that exposes “normalized” properties (for example, gain, high-frequency, low-frequency) regardless of which union member is active.

2. Maps for IndexElement and Data IndexElement
- The `Range` type is used as the key in the `map<Range, UINT32>` and `map<Range, UINT32, CCompareLower>`.
- In C++ and similar languages you should clearly define:
  - How two `Range` objects compare (for the strict weak ordering required by `std::map`).
  - How to check if a `Range` overlaps a requested time interval (this is separate from the ordering).
- A common approach is:
  - Order `Range` objects by Begin time, then by End.
  - For lookup by time interval, do a `lower_bound`/`upper_bound` search and then check overlap explicitly.

3. Collections keyed by PageName
- For `map<std::wstring, Page>` and `map<std::wstring, vector<ChannelDisplayInfo>>`, ensure that:
  - `Page.PageName` is unique (as stated in the Page structure description).
  - You normalize the key consistently (for example, case-sensitive or case-insensitive) and document that behavior.

4. C# SortedList / SortedSet usage
- When using `SortedList<Range, uint>` or `SortedSet<Range>` in C#:
  - Provide a custom `IComparer<Range>` that implements ordering consistent with how you search by time.
  - Be aware that `SortedList` uses the key for indexing; if you need overlapping ranges, you will typically:
    - Store all Data IndexElements in a list;
    - Use binary search on the Begin value;
    - Then scan forward/backward to find overlapping ranges.

5. Memory vs performance
- For very large recordings, consider:
  - Keeping only Indices in memory and reading packets on demand.
  - Or using lightweight summaries (for example, store only `Range` and offset, not the full packet) when building in-memory maps.
- For smaller recordings, it is usually acceptable (and simpler) to read all Page, Channel, and Index structures into memory at startup.

### 12.3. Strategy for Reading Packets

Following are a few ways of reading the recording file packets, with implementation details.

| # | Strategy | Implementation details |
|---|----------|------------------------|

| 1 | Read the complete generic packet in one operation (header + data), then parse the data part (see Generic Packet Structure). | - In this strategy, some structures can be parsed directly from the binary data part. <br> - In C++, this is the easiest way to read generic packets. <br> - The data part can be directly type-cast into an object of the packet types by using C++ static_cast. <br> - The following packet types can be directly type-cast from the generic packet data part: a) Trailer, b) Page, c) ChannelDisplayInfo, d) Channel. <br> - The remaining structures can be read by declaring their structures in the programming language and reading them individually using a file or memory binary stream. |
| 2 | Read only the header part first, then sequentially read individual fields of the structure based on the Packet Type in the header. | - In this strategy, all structures are parsed individually, field by field. <br> - The PacketHeader is read first to determine PacketType, and the subsequent bytes are then read and interpreted one member at a time according to the corresponding structure definition. |

### 12.4. Data Validation, Error/Exception Handling

The following table describes some of the validations that can be performed on the data read from the file, and the error/exception handling that can be added in the programming language while implementing a file reader utility.

| # | Action | Description |
|---|--------|-------------|
| 1 | Data validation | - Validate PacketHeader.PacketType (see PacketHeader). The type of the packet can be checked against the expected value to ensure that the packet read is of the correct type. <br> - Validate structure length fields. For example, the PacketHeader.PacketSize field can be validated so that it is not negative and is within an expected range. <br> - If the expected value of a length field is known in advance, or can be cross-checked with other fields, perform those cross-checks as well. |
| 2 | Errors/exception handling | - File read errors/exceptions — any file I/O error or exception should be caught to detect unexpected conditions (e.g., truncated file, permission issues, or read failures). <br> - Memory allocation exceptions — any exception while allocating memory (for buffers, structures, collections, etc.) should be caught to detect unexpected failures and to allow the application to fail gracefully or to report detailed error information. |

## 12.5. Interpretation of the Decoded Data Buffer

Channels in a decoded Data packet are arranged in a channel-interleaved format (see Data).

| Sample index | Channel 1 | Channel 2 | Channel 3 | ... | Up to Data.NumChannels |
| --- | --- | --- | --- | --- | --- |
| Sample 1 | Ch1_S1 | Ch2_S1 | Ch3_S1 | ... | ... |
| Sample 2 | Ch1_S2 | Ch2_S2 | Ch3_S2 | ... | ... |
| ... | ... | ... | ... | ... | ... |
| Up to Data.NumSamples | Channel 1 | Channel 2 | Channel 3 | ... | Up to Data.NumChannels |

This decoded data can be exported into a CSV file format, with separate channel data contained in each column (one column per channel). When opened in a tool such as Microsoft Excel, each column represents a channel and standard charting tools can be used to produce waveform plots.

Figure: Example CSV opened in Excel showing interleaved channel data as columns and samples as rows.

Figure: MS Excel view of a CSV file showing decoded samples with a simple line plot (Column E)

### 12.5.1. Plotting Channels
Plotting channel samples in an application window requires the following values and parameters:

- a. Collection of decoded samples
  - A channel-wise array or list of decoded samples.
  - For example, one array/list per channel, or a 2-D structure [channel][sampleIndex].

- b. Sampling rate
  - Recording.SampleRate (see Recording Type) contains the sampling rate of the recording.
  - The sampling rate determines how many samples must be mapped to a unit of time on the chart scale (e.g., samples per second).

- c. Scrolling rate (mm/sec)
  - Page.ScrollRate (see Page) contains the scrolling rate in mm/sec.
  - Scroll rate simulates the EKG paper speed on the waveform display.
  - Higher scroll rates expand/zoom the sample data horizontally; lower scroll rates condense it.

- d. Channel scale
  - ChannelDisplayInfo.Scale (see ChannelDisplayInfo) is the channel amplitude multiplier.
  - All sample values are multiplied by 2^Scale to obtain scaled values.

- e. Y-position
  - ChannelDisplayInfo.YPosition (see ChannelDisplayInfo) is the baseline of the waveform, expressed as a percentage of the window height.

- f. Color
  - ChannelDisplayInfo.Color (see ChannelDisplayInfo) is the color used to draw the channel sample data.
  - RGB values are specified in the hexadecimal format 0x00bbggrr (see Color Values).

#### 12.5.1.1. Helpful plotting formulae

#### 12.5.1.1. Helpful plotting formulae

1. Formula: Double DataPoints = SampleRate  
   Description: Set the number of data points per second to Recording.SampleRate (see Recording Type).

2. Formula: Double DotsPerMM = ScreenDPI / 25.4  
   Description: Compute the number of display dots (pixels) per millimeter. Since 1 inch = 25.4 mm, and ScreenDPI is typically 96 or higher (dots per inch).

3. Formula: Double XInc = DotsPerMM * ScrollRate / DataPoints  
   Description: Calculate the X-axis increment (in pixels) between successive samples. ScrollRate is Page.ScrollRate (mm/sec). XInc should ideally be at least 1 pixel.

4. If XInc < 1, calculate a Decimation factor  
   Description: Compute a decimation factor to reduce the number of samples so that XInc becomes at least 1 pixel.

5. Formula: DataPoints = SampleRate / Decimation  
   Description: After choosing a suitable decimation factor, recompute DataPoints. Increment the decimation factor by 1 until XInc is at least 1.

6. Formula: SamplesPerPixel = WindowSize / XInc * Decimation  
   Description: Relate window width to number of samples per pixel. WindowSize is the size of the available waveform window (in pixels).

7. Converting sample value (INT16) into millivolts  
   Formula: MvValue = ((SampleValue * 1.0f) / 65536) * channel_gain  
   Description: MvValue is the sample value in millivolts. SampleValue is the decoded INT16 sample. channel_gain is provided in the Channel properties (see CHANNEL_PROPERTIES).

## 13. Appendix: Data Packet Decoder

### 13.1. Background about Data compression setting in LabSystem PRO

In LabSystem PRO, the waveform data stored in a Data packet can be compressed using one of two arithmetic-difference encodings:
- 12-bit compression (default)
- 16-bit compression

The compression mode is selected in the LabSystem PRO customization window. When reading a recording file:
- Data packets created with 12-bit compression must be decoded with Decode12.
- Data packets created with 16-bit compression must be decoded with Decode16.

The CompType/flags field of the Data packet header indicates which encoding is used (value 7 for 12-bit, value 4 for 16-bit).

## 13.2. Code Listing

The following C++ functions decode LabSystem PRO encoded Data packets into 16-bit signed sample values.

Figure: LabSystem PRO customization window showing the Recording Compression setting (12 or 16)

### 13.2.1. Function Decode16

Description  
Decodes a Data packet whose samples were encoded using 16-bit arithmetic difference encoding.

Parameters
- pSrc – Pointer to the source binary data (start of encoded block).
- pDest – Pointer to the destination buffer for decoded samples. Must be pre-allocated with capacity for nChannels * nSamples samples.
- nChannels – Number of channels contained in the Data packet.
- nSamples – Number of samples per channel.

Returns  
Number of decoded samples (i.e., nChannels * nSamples).

C++ Code
```
int Decode16(PByte pSrc, PInt16 pDest, UInt16 nChannels, UINT32 nSamples)
{
    int retVal = 0;
    INT16* pIndex = (INT16*)pSrc;
    PByte pCode = PByte(pIndex);
    UINT32 curr_sample;
```

### C++ Code (continued)
```
UINT32 prev_sample;

for (unsigned i = 0; i < nChannels; i++)
{
    unsigned shift = 0;
    Sample* dst = pDest + i;
    pCode = PByte(pIndex + (nSamples >> 2));

    // get 1st sample
    prev_sample = *((Sample*)pCode);
    pCode += 2;

    for (unsigned j = 0; j < nSamples; j++)
    {
        // get index nibble for this sample
        INT32 delta = *pIndex & (0xF << shift);
        delta >>= shift;

        if (delta == 8)
        {
            // 8 bit delta?
            delta = *((signed char*)pCode++);
            if (delta == 0)
            {
                // the sample value follows in next 2 bytes
                curr_sample = *((Sample*)pCode);
                pCode += 2;
            }
            else
            {
                // an 8 bit delta
                curr_sample = prev_sample - delta;
            }
        }
        else
        {
            if (delta & 8)
                // negative delta
                curr_sample = prev_sample - (delta | 0xFFFFFFF0);
            else
                curr_sample = prev_sample - delta;
        }

        // Value: new value is the difference
        *dst = (INT16)(prev_sample = curr_sample);

        // interleave - it is done this way to optimize out the
        dst += nChannels;

        shift += 4;
        if (shift > 12)
        {
            shift = 0;
            ++pIndex;
```

```cpp
}
// next code byte is start of index words for next channel
pIndex = ((INT16*)pCode);
retVal += nSamples;
}
return retVal;
}
```

### 13.2.2. Function Decode12

#### Description
Decodes a Data packet whose samples were encoded using 12-bit arithmetic difference encoding.

#### Parameters
- pSrc – Pointer to the source binary data (start of encoded block).
- pDest – Pointer to the destination buffer for decoded samples. Must be pre-allocated with capacity for nChannels * nSamples samples.
- nChannels – Number of channels contained in the Data packet.
- nSamples – Number of samples per channel.

#### Returns
Number of decoded samples (i.e., nChannels * nSamples).

#### C++ Code
```cpp
int Decode12(PByte pSrc, PInt16 pDest, UInt16 nChannels, UINT32 nSamples)
{
    int retVal = 0;
    PUint16 pIndex = (PUInt16)pSrc;
    PByte   pCode  = PByte(pIndex);
    UINT32  prev_sample;
    UINT32  curr_sample;

    for (unsigned i = 0; i < nChannels; i++)
    {
        unsigned shift = 0;
        Sample* dst = pDest + i;
        pCode = PByte(pIndex + (nSamples >> 2));

        // get 1st sample
        prev_sample = *((Sample*)pCode);
        pCode += 2;

        for (unsigned j = 0; j < nSamples; j++)
        {
            // get index nibble for this sample
```

```
INT32 delta = ((*pIndex) & (0xF << shift)) >> shift;

if (delta == 8)
{
    // 8 bit delta?
    delta = *((signed char*)pCode++);
    if (delta == 0)
    {
        // the sample value follows in next 2 bytes
        curr_sample = *((Sample*)pCode);
        pCode += 2;
    }
    else
    {
        // an 8 bit delta
        curr_sample = prev_sample - delta;
    }
}
else
{
    if (delta & 8)
        // negative delta
        curr_sample = prev_sample - (delta | 0xFFFFFFF0);
    else
        curr_sample = prev_sample - delta;
}

*dst = (Sample)(prev_sample = curr_sample) << 4;
dst += nChannels; // interleave

shift += 4;
if (shift > 12)
{
    shift = 0;
    ++pIndex;
}
}

// next code byte is start of index words for next channel
pIndex = (UInt16*)pCode;
retVal += nSamples;
}

return retVal;
}
```

### 13.2.3. Function Decode

#### Description
Wrapper function that selects either Decode12 or Decode16 based on the Data packet header flags and decodes the packet accordingly.

#### Parameters
- pSrc – Pointer to the source binary data.
- pDest – Pointer to the destination buffer (must be pre-allocated).
- header – Reference to the DataPacketHeader corresponding to the Data packet.
  - header.m_nChannels – Number of channels.
  - header.m_nSamples – Number of samples per channel.
  - header.m_flags – Compression flag:
    - 7 → 12-bit encoding → call Decode12
    - 4 → 16-bit encoding → call Decode16

#### Returns
Number of decoded samples, or 0 if the compression flag is unsupported.

#### C++ Code
```cpp
int Decode(PByte pSrc, PInt16 pDest, DataPacketHeader& header)
{
    UINT32 nChannels = header.m_nChannels;
    UINT32 nSamples  = header.m_nSamples;

    if (header.m_flags == 7)
    {
        return Decode12(pSrc, pDest, (UInt16)nChannels, nSamples);
    }
    else if (header.m_flags == 4)
    {
        return Decode16(pSrc, pDest, (UInt16)nChannels, nSamples);
    }
    else
    {
        return 0;
    }
}
```