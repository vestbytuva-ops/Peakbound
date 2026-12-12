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
| Frontflip | E |
| Backflip | Q |
| Pause and resume | Esc |
| Restart the run | R |
| Navigate menus | Click, or use the arrow keys and press Enter |

If the tank empties, you can still coast, brake and tilt in the air. Roll into a fuel can to restart the engine. The run ends when you have been almost stationary for two seconds and cannot coast to a can. The start line stops you from reversing below zero metres.

## Driving the mountains

Start on Mountain Road to practise double jumps. Build up speed before the long climbs on Kilimanjaro. On Mount Everest, slow down before the ice. K2 combines steep passes with both ice and mud.

Each mountain has five stages. When you reach 500, 1,200, 2,500 or 4,000 metres, the next section starts a harder stage. Follow the coin arcs over jumps. Fuel cans normally appear every 95 to 145 metres. Extra cans shorten the gaps to 40 to 80 metres on the steepest stretches.

In the garage, point at an upgrade to see its price below the list. You can also use the arrow keys to highlight an affordable upgrade. Click or press Enter to buy it. At 5/5 the upgrade is complete.

## Goals and rewards

- **Free Drive.** Try to beat your distance record. The run ends if your car stays upside down for 0.75 seconds. The live distance goes down if you roll back. The results show the farthest point you reached.
- **Mountain Mail.** Drive as far as you can while keeping at least one gift on board. Pass a cabin close to the ground to make a delivery. Each cabin counts once. There is no delivery limit. Distance decides the record, with deliveries breaking ties. Losing both gifts ends the run. If you roll over, the car is put back on its wheels.
- **Escape.** The skeletons chase you from behind. Watch **Lead** to see how close they are. It turns gold at 5 metres and red at 3. The pack grows as you drive, speeds up for 45 seconds and sprints when you pull ahead. Hills and mud slow it down. Staying upside down also ends the run.

In Mountain Mail, a hard landing can bounce the rear gift into the air. At high speed you can drive out from under it. You keep the gift if it lands back on the bed. You only lose it when it falls completely over the rear rail. The gift by the driver stays secure during the first fall. Ease off the gas before a jump and try to land on both wheels.

A coin pickup gives you **5 peaks**. Land a frontflip or backflip on your wheels to earn **10 peaks** per turn. A double flip earns **20 peaks**. If one wheel touches first, you have just over half a second to steady the car.

In **Previous Runs**, select a run to race its ghost. Every race uses the current road and driving rules. A ghost marked **Pace only** follows the current road at its recorded pace because the hills have changed since that run. Other ghosts repeat the recorded jumps and landings. You can keep driving after the recording ends. Select **Turn Off Ghost** to drive alone.

## Test drive

Press **F1** while driving to try a copy of your run. Press **F1** again to resume the original. **R** resets the copy, even after a catch. Test drives do not change your balance, records or saved replays.

| Key | Action |
| --- | --- |
| F2 | Place a guard ready to grab the car just ahead in Free Drive or Escape. |
| F3 | Clear the pack and guards for this test. You can still use F2. |
| F4 | Toggle the car and guard hitboxes and the red line where the pack catches you. |
| F5 / F6 | Almost empty the tank or fill it. |
| F7 | Start rolling six metres before the nearest uncollected fuel can. |
| F8 | Return to the start line. |
| F9 | Lose one gift in Mountain Mail. |

To test coasting in Free Drive, press **F5** and then **F7** without accelerating. To test a stranded car, press **F8** and **F5** and wait. In Escape, use **F3** first to keep the pack from ending the test early.
