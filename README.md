# Peakbound

Drive over mountain passes, keep your balance on the ice, and build up speed for the next climb. Your first run starts on Mountain Road. Spend the peaks you collect on new mountains or car upgrades in the garage.

## Start the game

1. Extract the entire ZIP into a folder you can write to.
2. Open a terminal in the folder containing `main.py`, `game`, and `assets`.
3. With Python and pygame installed, run `python main.py`. If your system uses `py` or `python3`, use that command to run `main.py`.
4. Select **Play**, pick a mode, and choose **Start Driving**.

When the game first saves, it creates `saves/saves.json` with your balance, upgrades, settings, and previous runs.

## Project documentation

Save your PDF in `assets/docs/` with any filename. Select **Documentation** on the main menu to open it. If the folder contains several PDFs, the game opens the first one in alphabetical order.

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
- **Mountain Mail.** Drive as far as you can while keeping at least one gift on board. Pass a cabin close to the ground to make a delivery. Each cabin counts once. There is no delivery limit. Distance decides the record, with deliveries breaking ties. Losing both gifts ends the run. If you roll over, the car is put back on its wheels.
- **Escape.** Drive as far as you can before the skeletons catch you. The run also ends if your car stays upside down.

In Mountain Mail, a gift can fall off if it hits the edge of the cargo bed at speed or the car lands hard after a jump. A softer landing can also knock a gift loose if it has already slid toward the edge or the car is spinning quickly. After one gift falls, the other stays on for at least half a second.

A coin pickup gives you **5 peaks**. Each full frontflip or backflip earns **10 peaks** when you land on your wheels. In **Previous Runs**, you can choose a recording and race its ghost on the same course version. You can keep driving after the recording ends.
