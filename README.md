# NXT Explorer

A macOS desktop application for driving a LEGO Mindstorms NXT 2.0 robot,
mapping its environment with one or two ultrasonic sensors, and visualising
the resulting map in real time.

---

## Requirements

- **macOS** 10.15 or newer  
- **Python** 3.9 or newer (comes pre-installed on macOS; check with `python3 --version`)
- **nxt-python** ≥ 3.3 (installed via pip)

---

## Setup

### 1. Install Python dependencies

```bash
cd /path/to/NXT-Explorer
pip install -r requirements.txt
```

For **USB mode** you also need `libusb`:

```bash
brew install libusb
```

### 2. Pair the NXT via Bluetooth (recommended connection method)

1. On the NXT brick: go to **Bluetooth → On**, then **Visibility → Visible**.
2. On your Mac: **System Settings → Bluetooth** → find the device named `NXT`
   (or whatever name you set on the brick) and click **Connect**.
3. macOS will create a virtual serial port – you do **not** need the port
   number; nxt-python discovers the brick automatically.

### 3. Run the application

```bash
python main.py
```

### 4. Test without hardware (simulation mode)

```bash
python test_without_robot.py
```

This launches the full UI inside a simulated 300 × 200 cm room with two
obstacle boxes.  Any device name/address can be entered in the Connect panel.

---

## How to use

1. **Connect** – enter the NXT brick name (default `NXT`), choose
   Bluetooth or USB, then click **Connect**.  A green status indicator
   confirms success.

2. **Configure** – in the *Control* panel select:
   - **Algorithm** (see below)
   - **Number of sensors** (1 or 2)
   - **Sensor ports** (default: S4 primary, S1 secondary)
   - **Motor ports** (default: A left, B right)
   - **Wheel diameter** and **wheelbase** (physical measurements of your robot)
   - **Obstacle threshold** in cm (default 10)

3. **Start** – click **Start**.  The robot begins exploring; the map updates
   in real time.

4. **Stop** – click **Stop** at any time.  The robot brakes and the log is
   saved automatically.

5. **Download log** – click **Download log** in the *Log* panel to save the
   coordinates file to any location.

---

## Exploration algorithms

### Algorithm 1 – Random Exploration

The robot picks a random target distance (20–60 cm) and drives forward.
If it detects an obstacle within 10 cm it stops, records the obstacle,
then rotates a random angle (±30°–150°) before continuing.

- **Pros**: Simple, good for initial exploration of unknown spaces.  
- **Cons**: May revisit the same area many times.

### Algorithm 2 – No-Revisit Random

Same random walk as Algorithm 1 but maintains a 15 × 15 cm grid of
visited cells.  Before each step the algorithm evaluates 8 candidate
headings and prefers directions that lead to cells not yet visited.
Falls back to random if no unvisited direction is available.

- **Pros**: More efficient coverage than pure random.  
- **Cons**: Grid memory is in RAM only; on restart the visited-cell
  history is lost.

### Algorithm 3 – Systematic (Lawnmower)

A boustrophedon sweep: the robot drives forward until it hits a wall,
turns 90°, advances one strip width (25 cm by default), turns 90° back
in the opposite direction, and repeats.  After `MAX_ROWS` row transitions
(default 20) the mission ends.

- **Pros**: Guarantees full coverage of a convex area.  
- **Cons**: Struggles in rooms with internal obstacles; relies heavily on
  odometry accuracy.

---

## Two-sensor operation

When two ultrasonic sensors are selected they **alternate in 1-second
time-slots**: sensor 1 is read for 1 s, then sensor 2 is read for 1 s,
then sensor 1 again, and so on.  This prevents acoustic crosstalk between
the 40 kHz bursts.

Connect the primary (front-facing) sensor to port **S4** and the secondary
sensor (e.g. side-facing) to port **S1**, or change the ports in the UI.

---

## Log file format

Logs are written to `~/Documents/nxt_map_YYYYMMDD_HHMMSS.txt`.

```
TIMESTAMP    TYPE       X_CM    Y_CM    HEADING_DEG   DISTANCE_CM
10:23:01.452 POSITION    0.00    0.00        0.0
10:23:01.953 POSITION    4.21    0.31        1.2
10:23:04.110 OBSTACLE   18.45    1.03        2.1        8.0
...
```

Columns are tab-separated.  `DISTANCE_CM` is only present for `OBSTACLE`
entries.

---

## Known limitations

| Limitation | Notes |
|---|---|
| **Dead-reckoning drift** | Position accuracy degrades over time without external reference. Calibrate wheel diameter and wheelbase carefully. |
| **Turn calibration** | The `TURN_90_SECS` constant in `nxt_controller/robot.py` must be tuned to your specific robot. |
| **Ultrasonic range** | The NXT ultrasonic sensor has a reliable range of ~10–150 cm; readings below ~5 cm and above ~200 cm may be unreliable. |
| **Sensor alternation latency** | The 1-second slot means a fast-moving robot could travel ~10 cm between sensor readings on the secondary sensor. |
| **BT on macOS Monterey+** | Classic Bluetooth (RFCOMM) pairing on modern macOS can be unstable. If connection fails, try USB. |
| **No absolute positioning** | The map is relative to the starting position (0, 0). Restarting the robot resets the coordinate origin. |

---

## Project structure

```
NXT Explorer/
├── main.py                   Entry point
├── test_without_robot.py     Simulation / UI test mode
├── requirements.txt
├── README.md
├── nxt_controller/
│   ├── connection.py         NXT Bluetooth/USB connection
│   ├── motors.py             Motor control + dead-reckoning odometry
│   ├── sensors.py            Ultrasonic sensor polling (1 or 2)
│   └── robot.py              High-level robot façade + shared state
├── algorithms/
│   ├── base.py               Abstract base algorithm
│   ├── random_explore.py     Algorithm 1: Random walk
│   ├── no_revisit.py         Algorithm 2: Random, no revisit
│   └── systematic.py         Algorithm 3: Lawnmower sweep
├── data/
│   └── logger.py             Obstacle + position log file
└── ui/
    ├── app.py                Main tkinter window
    ├── connection_panel.py   BT/USB settings + connect button
    ├── control_panel.py      Algorithm selector + parameters
    ├── map_view.py           Live canvas map
    └── log_panel.py          Log viewer + download
```
