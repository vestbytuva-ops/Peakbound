# Peakbound

Drive over mountain passes, keep your balance on the ice, and build up speed for the next climb. Your first run starts on Mountain Road. Spend the peaks you collect on new mountains or car upgrades in the garage.

## Start the game

1. Extract the entire ZIP into a folder you can write to.
2. Open a terminal in the folder containing `main.py`, `game`, and `assets`.
3. With Python and pygame installed, run `python main.py`. If your system uses `py` or `python3`, use that command to run `main.py`.
4. Select **Play**, pick a mode, and choose **Start Driving**.

When the game first saves, it creates `saves/saves.json` with your balance, upgrades, settings, and previous runs.

## Project documentation

Place the project PDF next to `main.py` and name it `Documentation.pdf`. Select **Documentation** on the main menu to open it.

## Controls

| Action | Input |
| --- | --- |
| Accelerate | Right arrow or D |
| Brake and reverse | Left arrow or A |
| Tilt the car in the air | Up or down arrow |
| Pause and resume | Esc |
| Restart the run | R |
| Navigate menus | Click, or use the arrow keys and press Enter |

Fuel cans refill your tank. On the current course version, running out of fuel ends the run in every mode.

## Goals and rewards

- **Free Drive.** Try to beat your distance record. The run ends if your car stays upside down for 0.75 seconds. The live distance goes down if you roll back. The results show the farthest point you reached.
- **Mountain Mail.** Reach five different cabins with at least one of your two gifts. Pass close to the ground to deliver. Each cabin counts once. Losing both gifts ends the run. If you roll over, the car is put back on its wheels.
- **Escape.** Drive as far as you can before the skeletons catch you. The run also ends if your car stays upside down.

In Mountain Mail, a gift can fall off if it hits the edge of the cargo bed at speed or the car lands hard after a jump. A softer landing can also knock a gift loose if it has already slid toward the edge or the car is spinning quickly. After one gift falls, the other stays on for at least half a second.

A coin pickup gives you **5 peaks**. Each full frontflip or backflip earns **10 peaks** when you land on your wheels. In **Previous Runs**, you can choose a recording and race its ghost on the same course version. In Mountain Mail, the goal is to reach at least five cabins and at least one more than in the recording.

## Project structure

| File | Purpose |
| --- | --- |
| `main.py` and `game/game.py` | Create the window, handle events, and switch between menus, driving, pause, and results. |
| `game/run.py` and `game/cargo.py` | Track distance, peaks, and deliveries, decide when a run ends, and simulate the cargo. |
| `game/vehicle.py` | Defines the cars in `VEHICLES`. `VehicleSprite` draws the player and ghost cars. `Vehicle` adds wheel contact and driving physics. |
| `game/terrain.py` | Defines the mountains, shapes the road, and supplies the height and surface at each position. |
| `game/progress.py` and `game/replay.py` | Save progress and recordings. The ghost interpolates its pose between recorded frames. |

The course version in `game/__init__.py` lets old replays keep using the course they were recorded on.
