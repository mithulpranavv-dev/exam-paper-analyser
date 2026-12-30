import random

from PIL import Image, ImageDraw, ImageFilter, ImageFont
from reportlab.lib.pagesizes import A4
from reportlab.pdfgen import canvas

from app import store

SLUG = "sample-synthetic-os"
YEARS = [2020, 2021, 2022, 2023, 2024, 2025]
UNITS = [
    ("Processes", ["Process states and process control block", "CPU scheduling algorithms", "Threads and multithreading models", "Inter process communication"]),
    ("Synchronisation", ["Critical section problem", "Semaphores and monitors", "Deadlock prevention and avoidance", "Deadlock detection and recovery"]),
    ("Memory", ["Paging and translation lookaside buffer", "Segmentation", "Page replacement algorithms", "Thrashing and working set"]),
    ("Storage", ["File allocation methods", "Directory structure", "Disk scheduling algorithms", "RAID levels"]),
    ("Protection", ["Access matrix", "Authentication and passwords", "Virtual machines and hypervisors", "System calls and kernel modes"]),
]
BANK = {
    "Process states and process control block": ["Draw the process state diagram and explain each state.", "What information is stored in a process control block?", "Explain how a context switch saves and restores a process."],
    "CPU scheduling algorithms": ["Compare round robin and shortest job first CPU scheduling with an example.", "Compute average waiting time using priority scheduling for four jobs.", "Define turnaround time and response time of a CPU scheduler."],
    "Threads and multithreading models": ["Differentiate user level threads and kernel level threads.", "Explain the many to one and one to one multithreading models.", "What are the benefits of multithreading in a server?"],
    "Inter process communication": ["Explain message passing and shared memory communication between processes.", "What is a pipe? How do two processes use it to communicate?", "Describe direct and indirect communication using mailboxes."],
    "Critical section problem": ["State the three requirements of a solution to the critical section problem.", "Explain Peterson's solution for two processes.", "What is a race condition? Give an example."],
    "Semaphores and monitors": ["Solve the producer consumer problem using semaphores.", "Explain the dining philosophers problem using a monitor.", "Differentiate a binary semaphore and a counting semaphore."],
    "Deadlock prevention and avoidance": ["Explain the Banker's algorithm for deadlock avoidance with an example.", "How can the hold and wait condition be prevented?", "What is a safe state?"],
    "Deadlock detection and recovery": ["Explain deadlock detection using a wait for graph.", "Describe methods to recover a system from deadlock.", "When should a deadlock detection algorithm be invoked?"],
    "Paging and translation lookaside buffer": ["Explain address translation in paging with a neat diagram.", "How does a translation lookaside buffer reduce memory access time?", "What is internal fragmentation in paging?"],
    "Segmentation": ["Explain segmentation with a segment table.", "Differentiate paging and segmentation.", "How is a logical address converted to physical address in segmentation?"],
    "Page replacement algorithms": ["Find the page faults for FIFO, LRU and optimal page replacement.", "What is Belady's anomaly?", "Explain the second chance page replacement method."],
    "Thrashing and working set": ["What is thrashing and how can it be controlled?", "Explain the working set model.", "How does page fault frequency control the degree of multiprogramming?"],
    "File allocation methods": ["Compare contiguous, linked and indexed file allocation.", "Explain how an index block locates the blocks of a file.", "What is external fragmentation in contiguous allocation of files?"],
    "Directory structure": ["Explain single level, two level and tree structured directories.", "What is an acyclic graph directory?", "Describe the operations performed on a directory."],
    "Disk scheduling algorithms": ["Find the total head movement using SCAN and C-SCAN disk scheduling.", "Define seek time and rotational latency of a disk.", "Explain SSTF scheduling of disk requests."],
    "RAID levels": ["Explain RAID levels 0, 1 and 5 with diagrams.", "How does striping with parity improve reliability?", "What is mirroring?"],
    "Access matrix": ["Explain the access matrix model of protection.", "Compare access control lists and capability lists.", "What is a protection domain?"],
    "Authentication and passwords": ["Explain how passwords are stored using hashing and salt.", "What is two factor authentication?", "Describe biometric methods to verify a user."],
    "Virtual machines and hypervisors": ["Differentiate type 1 and type 2 hypervisors.", "Explain the benefits of virtual machines.", "What is paravirtualisation?"],
    "System calls and kernel modes": ["Explain the types of system calls with examples.", "Why does the processor need user mode and kernel mode?", "What happens when a program invokes a system call?"],
}


def topics():
    return [(unit, name) for unit, (_, names) in enumerate(UNITS, 1) for name in names]


def syllabus_lines():
    lines = ["SYNTHETIC SAMPLE SYLLABUS - Operating Systems"]
    for number, (title, names) in enumerate(UNITS, 1):
        lines.append(f"Unit {number}: {title}")
        lines.append("; ".join(names[:2]) + ";")
        lines.append("; ".join(names[2:]))
    return lines


def papers(seed=7):
    rng = random.Random(seed)
    every = topics()
    weights = [rng.uniform(0.2, 2.0) for _ in every]
    result = {}
    for year in YEARS:
        rows = []
        for unit in range(1, 6):
            members = [(n, weights[i]) for i, (u, n) in enumerate(every) if u == unit]
            names = [m[0] for m in members]
            chances = [m[1] for m in members]
            for marks, count in ((2, 2), (13, 1)):
                for _ in range(count):
                    name = rng.choices(names, chances)[0]
                    text = rng.choice(BANK[name])
                    while any(r["text"] == text for r in rows):
                        name = rng.choices(names, chances)[0]
                        text = rng.choice(BANK[name])
                    rows.append({"unit": unit, "marks": marks, "text": text, "topic": name})
        result[year] = rows
    return result


def paper_lines(year, rows):
    lines = [f"SYNTHETIC SAMPLE - not a real exam paper - {year}", "Operating Systems"]
    for number, row in enumerate(rows, 1):
        if number == 1 or rows[number - 2]["unit"] != row["unit"]:
            lines.append(f"UNIT {['I', 'II', 'III', 'IV', 'V'][row['unit'] - 1]}")
        lines.append(f"{number}. {row['text']} ({row['marks']} marks)")
    return lines


def write_pdf(path, lines):
    page = canvas.Canvas(str(path), pagesize=A4)
    y = A4[1] - 50
    page.setFont("Helvetica", 10)
    for line in lines:
        page.drawString(45, y, line)
        y -= 19
        if y < 50:
            page.showPage()
            page.setFont("Helvetica", 10)
            y = A4[1] - 50
    page.save()


def scan_image(lines, photo, seed):
    rng = random.Random(seed)
    image = Image.new("L", (1700, 2200), 250)
    draw = ImageDraw.Draw(image)
    font = ImageFont.load_default(size=29)
    for index, line in enumerate(lines):
        draw.text((90, 90 + index * 52), line, font=font, fill=25)
    if not photo:
        return image
    image = image.rotate(0.8, expand=False, fillcolor=235, resample=Image.BICUBIC)
    shade = Image.linear_gradient("L").resize(image.size).point(lambda v: int(v * 0.2))
    image = Image.composite(Image.new("L", image.size, 90), image, shade)
    noise = Image.frombytes("L", image.size, rng.randbytes(image.width * image.height))
    return Image.blend(image, noise, 0.07).filter(ImageFilter.GaussianBlur(0.8))


def create(seed=7):
    folder = store.subject_dir(SLUG)
    (folder / "papers").mkdir(parents=True, exist_ok=True)
    (folder / "SYNTHETIC").write_text("Made-up data for testing. Not real exam papers.\n")
    write_pdf(folder / "syllabus.pdf", syllabus_lines())
    everything = papers(seed)
    for year, rows in everything.items():
        lines = paper_lines(year, rows)
        if year == 2021:
            scan_image(lines, False, seed).save(folder / "papers" / f"{year}.pdf", resolution=200)
        elif year == 2023:
            scan_image(lines, True, seed).save(folder / "papers" / f"{year}.jpg", quality=80)
        else:
            write_pdf(folder / "papers" / f"{year}.pdf", lines)
    return everything
