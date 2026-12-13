# Peakbound
Drive over mountain passes, keep your balance on the ice, and build up speed for the next climb. Your first run starts on Mountain Road. Spend the peaks you collect on new mountains or car upgrades in the garage.
Peakbound has been rated as the number 1 game in App Store and Play Store.

Here are some reviews left by our players: 

> "I could never live a day without Peakbound, it is so PEAK!" — *Unknown user*

> "This game has really changed my life. It shows us how far you can make it in life with discipline." — *Gamer*

> "Some people might say that this is a copy of Hill Climb Racing, but legends say that Hill Climb Racing copied Peakbound." — *Unknown user*


## Start the game

1. Extract the entire ZIP into a folder you can write to.
2. Open a terminal in the folder containing `main.py`, `game`, and `assets`.
3. With Python and pygame installed, run `python main.py`.
4. Select **Play**, pick a mode, and choose **Start Driving**.

The game was tested with Python 3.12.10 and pygame 2.6.1. No other packages are needed.
When the game first saves, it creates `saves/saves.json` with your balance, upgrades, settings, and previous runs.

## Controls

| Action | Input |
| --- | --- |
| Accelerate | Right arrow or D |
| Brake and reverse | Left arrow or A |
| Tilt the car in the air | Up or down arrow |
| Frontflip | E |
| Backflip | Q |
| Pause and resume | Esc |
| Restart the run | R |
| Navigate menus | Click, or use the arrow keys and press Enter |

## Goals and rewards

- **Free Drive.** Try to beat your distance record. The results show the farthest point you reached. Staying upside down ends the run.
- **Mountain Mail.** Drive as far as you can while keeping at least one gift on board. Pass a cabin close to the ground to make a delivery. Each cabin counts once. There is no delivery limit. Distance decides the record, with deliveries breaking ties. Losing both gifts ends the run.
- **Escape.** The skeletons chase you from behind. Watch **Lead** to see how close they are. It turns gold at 5 metres and red at 3. The pack grows as you drive, speeds up for 45 seconds and sprints when you pull ahead. Hills and mud slow it down. Staying upside down also ends the run.

A gift can bounce and land back in the car. You only lose it when it falls all the way out.
In every mode, an empty tank cuts engine power. You can still brake and roll to a fuel can. The run ends if you are almost still for two seconds and cannot reach a can.

A coin pickup gives you **5 peaks**. Land a frontflip or backflip on your wheels to earn **10 peaks** per turn. A double flip earns **20 peaks**.

## How the game works

- `Terrain` uses the mountain's seed and section number to build the same road on every visit. It only needs to build the sections near the car.
- `Run` checks the rules for each mode. All four cars share the physics in `Vehicle`. Their speed, grip and fuel use come from `VehicleSpec`.
- `ReplayRecorder` saves positions and angles. These use more space than key presses, but the ghost can follow the recorded path even if the driving controls change.

## Information for all users

> [!NOTE]
> The game development documentation is not ready to ship with the game yet, so the `docs` folder is currently empty.

To use **Documentation**, put a PDF in `assets/docs`. If the folder contains several PDFs, the game opens the first one in alphabetical order using your default PDF viewer.

> [!IMPORTANT]
> This game is being developed as a project for the IT2 subject.

Thank you for trying out my game! If you find any issues, please open an issue on GitHub or send me an email.
