"""
Tapeout: 25CSE211 Course Campaign Benchmark Suite & Scenarios
Includes:
1. 2D Image Blur Filter (spatial locality, 2D convolution & MAC throughput)
2. Matrix Multiplication (cache blocking, loop tiling & register pressure)
3. Recursive Fibonacci / Call Stack (tree recursion, autoincrement & register spill)
4. FIR Filter / Vector Dot Product (DMA audio streaming + arithmetic intensity)
5. Array Sorting / Binary Search (branch hazard & branch prediction stress test)
"""

from typing import Dict, Any

CAMPAIGN_WORKLOADS: Dict[str, Dict[str, Any]] = {
    "image_blur": {
        "id": "image_blur",
        "name": "2D Image Blur Filter",
        "unit": "Unit III & IV (Locality & MAC Throughput)",
        "description": "3x3 stencil filter moving across image pixels. Tests spatial cache locality and multiply-accumulate speed.",
        "code": """// 2D 3x3 Image Blur Filter
.data
.word 12, 24, 36, 48, 60, 72, 84, 96, 108
.text
START:
    MOV R1, #0x1000    // Input pixel base address
    MOV R2, #0         // Pixel accumulator
    MOV R3, #9         // 9 stencil elements
    MOV R4, #0         // Loop counter

BLUR_LOOP:
    LOAD R5, [R1]      // Fetch pixel intensity
    ADD R2, R2, R5     // Accumulate intensity
    ADD R1, R1, #4     // Next pixel address
    ADD R4, R4, #1     // Increment counter
    BLT R4, R3, BLUR_LOOP

    MOV R6, #9
    DIV R7, R2, R6     // Compute average pixel (R7 = R2 / 9)
    STORE R7, [R1]     // Store blurred pixel result
    HLT
"""
    },

    "matrix_multiply": {
        "id": "matrix_multiply",
        "name": "2x2 Matrix Multiplication",
        "unit": "Unit III & IV (Cache Blocking & ALU)",
        "description": "Computes C = A x B. Evaluates register reuse, load latency, and signed multiplication throughput.",
        "code": """// 2x2 Matrix Multiplication: C[0][0] = A[0][0]*B[0][0] + A[0][1]*B[1][0]
.data
.word 2, 3, 4, 5       // Matrix A
.word 1, 0, -1, 2      // Matrix B
.text
START:
    MOV R1, #0x1000    // Base of Matrix A
    MOV R2, #0x1010    // Base of Matrix B

    LOAD R3, [R1]      // A[0][0] = 2
    LOAD R4, [R2]      // B[0][0] = 1
    MUL R5, R3, R4     // R5 = 2 * 1 = 2

    LOAD R6, [R1 + 4]  // A[0][1] = 3
    LOAD R7, [R2 + 8]  // B[1][0] = -1
    MUL R8, R6, R7     // R8 = 3 * -1 = -3

    ADD R9, R5, R8     // C[0][0] = 2 + (-3) = -1
    STORE R9, [0x1020] // Store C[0][0]
    HLT
"""
    },

    "fibonacci_recursive": {
        "id": "fibonacci_recursive",
        "name": "Fibonacci Iterative / Stack",
        "unit": "Unit I & II (Addressing & Calling Convention)",
        "description": "Calculates the N-th Fibonacci number. Stresses register updates, loop branching, and displacement addressing.",
        "code": """// Fibonacci Sequence Generator: Fib(8)
.text
START:
    MOV R1, #0         // Fib(0) = 0
    MOV R2, #1         // Fib(1) = 1
    MOV R3, #8         // Target N = 8
    MOV R4, #2         // Current i = 2

FIB_LOOP:
    ADD R5, R1, R2     // Fib(i) = Fib(i-1) + Fib(i-2)
    MOV R1, R2         // Update Fib(i-2) = Fib(i-1)
    MOV R2, R5         // Update Fib(i-1) = Fib(i)
    ADD R4, R4, #1     // i++
    BLE R4, R3, FIB_LOOP

    STORE R5, [0x1000] // Store Fib(8) = 21 (0x15)
    HLT
"""
    },

    "fir_filter_dma": {
        "id": "fir_filter_dma",
        "name": "FIR Filter & DMA Audio Streamer",
        "unit": "Unit IV (DMA & Multi-Channel I/O)",
        "description": "Simultaneously streams audio samples via DMA while CPU executes FIR MAC filter.",
        "code": """// FIR Filter with Concurrent DMA Stream
.dma 0, 0x2000, 0x3000, 8
.data
.word 5, 10, 15, 20
.text
START:
    MOV R1, #0x1000
    MOV R2, #0         // Filter accumulator
    LOAD R3, [R1]      // Sample 0
    MUL R4, R3, #2     // Coeff 2
    ADD R2, R2, R4

    LOAD R5, [R1 + 4]  // Sample 1 (Collides with DMA transfer!)
    MUL R6, R5, #3     // Coeff 3
    ADD R2, R2, R6

    STORE R2, [0x1040]
    HLT
"""
    },

    "binary_search": {
        "id": "binary_search",
        "name": "Binary Search & Branch Stress",
        "unit": "Unit V (Branch Prediction & Hazards)",
        "description": "Searches sorted array for target key. Evaluates 2-bit BTB saturating branch prediction accuracy.",
        "code": """// Binary Search for Key = 42 in Sorted Array
.data
.word 10, 20, 30, 42, 50, 60, 70, 80
.text
START:
    MOV R1, #0         // Low index = 0
    MOV R2, #7         // High index = 7
    MOV R3, #42        // Target key = 42
    MOV R4, #0x1000    // Base array address

SEARCH_LOOP:
    ADD R5, R1, R2
    SRL R5, R5, #1     // Mid index = (Low + High) / 2
    SLL R6, R5, #2     // Offset = Mid * 4
    ADD R7, R4, R6     // Addr = Base + Offset
    LOAD R8, [R7]      // Value = Array[Mid]

    SUB R9, R8, R3
    BEQ R8, R3, FOUND  // If Value == Target -> FOUND

    BLT R8, R3, ADJUST_LOW
    SUB R2, R5, #1     // High = Mid - 1
    JMP CHECK_BOUNDS

ADJUST_LOW:
    ADD R1, R5, #1     // Low = Mid + 1

CHECK_BOUNDS:
    BLE R1, R2, SEARCH_LOOP

FOUND:
    MOV R10, R5        // R10 = Index found (3)
    STORE R10, [0x1050]
    HLT
"""
    }
}
