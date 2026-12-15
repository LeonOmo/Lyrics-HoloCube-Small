# Lyrics-HoloCube-Small

a project to display song lyrics on a screen over wifi with a hologram cube. Guide below

## Why does it exist?

- Screen & Text Fix: Making sure longer lyric lines actually show all the way through on small displays instead of cutting off or jumping back to old text.
- Hologram Vibes: Having a hologram cube setup over Wifi displaying stuff you like is just cool i guess?.

## Features

Lyrics Version:

- 5 Display Styles: `spotify`, `title_lyric`, `lyric_only`, `centered`, and `compact`.
- Hologram Cube Display: Shows the song lyrics over Wifi on a "hologram"
- Software: For Testing different styles, themes and easy control
- Auto Spotify Mode: Automaticly copies your spotify lyrics (not yet finished)

## Components

- Microcontroller: Esp32-C3 with 0.42 Screen
- 10x10 Hologram Cube

## BOM

| Item | Quantity | Total Price | Link | Description |
| --- | --- | --- | --- | --- |
| Esp32-c3 0.42 Display | 1 | 4.62 $ | https://de.aliexpress.com/item/1005007342383107.html | Brain with wifi |
| Optical Beam Separator | 1 | 8.50 $ | https://de.aliexpress.com/item/1005008868545722.html | Reflecting the screen to looking at you |
| Total | | 13.12 $ | | |

## Tools

- Arduino IDE (C++): Microcontroller programming
- Libarys
  - <Adafruit_GFX.h>
  - <Adafruit_SSD1306.h>
- Boards
  - Esp32 (expressif)
- Visual Code Studio (Python): Software Program
- Paint: Concept Making

## Case

Case "Open"

<img width="339" height="346" alt="Screenshot 2026-12-12 151703" src="https://github.com/user-attachments/assets/74e645af-fb68-4d83-8221-0671a7eeb9b5" />

Case "Enclosed"

https://cad.onshape.com/documents/dcf9f9090ae94f07538aa638/w/97ae57637dcf9671d69a99e6/e/3f800c85e80d608feb211add

<img width="701" height="525" alt="Screenshot 2026-12-14 174504" src="https://github.com/user-attachments/assets/05743b29-ba8c-4fb7-a9c8-17edae388407" />

## Firmware

!Ive used ai to make this Software (Python Code)!

<img width="814" height="925" alt="image" src="https://github.com/user-attachments/assets/917d154a-e46d-49d7-ba0b-71428e15e278" />

## Setup/installation instructions

Lyrics Version:

Download the hole folder "Software" / Also download arduino-cli and put in the same folder (software)

Open the file called "flasher.py" and connect your esp32-c3 to your pc
<img width="603" height="30" alt="image" src="https://github.com/user-attachments/assets/5313e1a1-c7a4-4b65-974d-c5550eb557bf" />

Put in what you will be using in this case, Esp32-c3 and 0.42 Oled
<img width="804" height="110" alt="image" src="https://github.com/user-attachments/assets/3f71cb40-1143-4867-b95a-cca054fcc993" />

Put in your wifi SSID (Name) and the password to it.
<img width="810" height="80" alt="image" src="https://github.com/user-attachments/assets/b0e030a3-dc49-4ab5-88a5-0948d366db5b" />

Last thing before flashing will be to put in which port the esp32-c3 is connected to right now
<img width="799" height="38" alt="image" src="https://github.com/user-attachments/assets/9357c8d4-27fa-4e99-8c55-8e02e92a4ea8" />

You can see which port its connected to on your device manager (Below COMs)

After you put in everything you needed click on "Flash Board"
<img width="823" height="778" alt="image" src="https://github.com/user-attachments/assets/93a5a119-1f4f-4167-bf17-17dc901ff185" />

Your Esp32 should flash its ip for a moment and than say it ready.

After it says its ready you can put in the Ip it just showed on screen (or leave it at lyrics-display.local (it automaticly connects to it)) and also put in which song it should display
<img width="803" height="114" alt="image" src="https://github.com/user-attachments/assets/3805f6d7-7f39-418c-8432-43ed592ce215" />

## Extras

Credits: 
- Omocat (Small Cat in Program)
- Sia Furler, Greg Kurstin (Example Song)
- My Friend gave me the idea
Early: This is the first version of my "holocube" series, "Lyrics" is just a version of the small "holocube", i will make more holocubes with different sizes but this will be the github for all the small holocube stuff. (0.42 Oled)

## Bonus

Concept Idea

<img width="740" height="606" alt="Screenshot 2026-12-12 124622" src="https://github.com/user-attachments/assets/3b61d946-3f50-41ad-8f1f-38b378880dd0" />

Working tests (`compact style´)

https://github.com/user-attachments/assets/f801d9a5-77f6-475e-9acc-0fbbb19d3b8a


