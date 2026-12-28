# The two Windows sessions: what you do

Reflex has to be measured on a real Windows desktop. The agents move the mouse and type by themselves, so this happens in a
second account on your laptop, never in yours. There are two sessions. You start each one, and then the laptop works alone.

| | When | How long | You can use the laptop |
|---|---|---|---|
| **Session 1:** set up and test | any day | about 2 hours (an estimate) | no |
| **Session 2:** the measurement | an evening, started before 01:00 | about 3 hours (an estimate; it took 2 on Ubuntu) | no |

**Three rules**

* **Leave your own account with Windows key + L, never with "Sign out".** The model and Claude run there and must stay on.
* **Leave the account `bench` with Ctrl + Alt + Del, then "Sign out".** Only that ends the measurement there. Do not just switch
  away: the programs would go on without a screen.
* The password of the new account is yours. Do not write it in the chat.

Read this page on your phone: you cannot see the chat while you are in the other account.

## Once, before session 1

1. Tell Claude in the chat that you want to start.
2. Make the account. Run this line in PowerShell and press **Yes** in the window that asks:

   ```powershell
   Start-Process powershell -Verb RunAs -ArgumentList '-NoExit','-Command','net user bench * /add'
   ```

3. A blue or black window asks for a password. Type a new one and press Enter, then type it again. **You see nothing while you
   type; that is normal.** At the end it says "The command completed successfully."
4. Write "account made" in the chat. **Do not sign in to it yet.** Claude copies the programs and then tells you to go on.

## Session 1, and session 2 again

1. Before session 2, restart the laptop, sign in to your own account, and open Claude and Ollama again.
   Then, each time: plug in the charger. Leave the lid open. Save your work and close your own programs, but not Claude and not Ollama.
2. Wait until Claude writes that you can switch.
3. Press **Windows key + L**. Choose **bench** at the bottom left and type its password.
4. Only the first time: Windows prepares the account for a few minutes. On the privacy page press **Accept**. Everywhere else
   press **Skip** or **Not now**. Do not sign in to a Microsoft account.
5. When you see the desktop, press **Windows key + R**, type this line and press Enter:

   ```text
   C:\Users\Public\reflex-bench\start.cmd
   ```

6. Wait until the black window says **"It works. Please leave the PC alone now"**. The picture on the screen gets larger;
   that is right. The window closes by itself.
7. Do not touch the mouse, the keyboard or the lid any more. Windows will open and close by themselves.

## When it is over

A window says **"Finished"**. Press **OK**, then **Ctrl + Alt + Del** and **Sign out**. Sign in to **your own account** and write
"I am back" in the chat. If you come back after the time in the table and there is no such window but nothing moves any more, take a photo,
sign out in the same way and send it.

## If something unexpected happens

| What you see | What to do |
|---|---|
| The black window says "This did not work" or shows an error | Take a photo, press Ctrl + Alt + Del and Sign out, go to your own account, send it in the chat |
| A message or a question that stays on the screen | Do not press anything in it. Take a photo, press Ctrl + Alt + Del and Sign out, go to your own account, send it |
| The laptop restarted | Sign in to your own account, open Claude, and write it in the chat. Finished parts are kept |
| You need the laptop urgently | Ctrl + Alt + Del, Sign out, then your own account. The part that was running is measured again later, the finished parts are kept |

When all Windows results are saved, Claude tells you how to delete the account and its folder.
