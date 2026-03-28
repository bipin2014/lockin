import cv2
import mediapipe as mp
import time
import subprocess
import argparse
import sys
import os
import glob

# --- Configuration Defaults ---
# You can change these here, or override them via command line (e.g. --debounce 1.5)
DEFAULT_DEBOUNCE_SEC = 3.0
DEFAULT_RESTORE_DEBOUNCE_SEC = 1.0
DEFAULT_VIDEO_PATH = "default.mp4"  # Put a default video file here


def launch_video(video_path: str, loop: bool = True):
    """Uses macOS 'open' to launch the video in QuickTime Player explicitly."""
    print(f"🔴 Distraction detected! Launching {video_path}")
    try:
        # -a explicitly targets an application
        subprocess.Popen(['open', '-a', 'QuickTime Player', video_path])
        
        # Give QT a moment to open, then tell it to play if it didn't auto-play
        time.sleep(1.0)
        
        loop_str = "true" if loop else "false"
        script = f'''
        tell application "QuickTime Player"
            set looping of document 1 to {loop_str}
            play document 1
        end tell
        '''
        subprocess.run(["osascript", "-e", script], capture_output=True)
    except Exception as e:
        print(f"Error launching video: {e}")

def is_video_playing() -> bool:
    """Checks if QuickTime is currently playing a video."""
    try:
        res = subprocess.run(["osascript", "-e", 'tell application "QuickTime Player" to get playing of document 1'], capture_output=True, text=True)
        return "true" in res.stdout.lower()
    except:
        return False

def quit_video():
    """Uses AppleScript to forcefully quit QuickTime Player."""
    print("🟢 Focus restored. Quitting QuickTime.")
    try:
        script = 'tell application "QuickTime Player" to quit'
        subprocess.run(["osascript", "-e", script], capture_output=True)
    except Exception as e:
        print(f"Error quitting video: {e}")

def is_phone_pose(landmarks) -> bool:
    """
    Heuristic to determine if user is looking at a phone.
    Expects a list of mediapipe.tasks.components.containers.landmark.NormalizedLandmark objects.
    """
    # Landmarks map (Y axis increases downwards):
    # Nose: 0
    # Left Shoulder: 11, Right Shoulder: 12
    # Left Wrist: 15, Right Wrist: 16
    # Left Hip: 23, Right Hip: 24
    
    nose = landmarks[0]
    left_shoulder = landmarks[11]
    right_shoulder = landmarks[12]
    left_wrist = landmarks[15]
    right_wrist = landmarks[16]
    left_hip = landmarks[23]
    right_hip = landmarks[24]
    
    # Calculate averages
    avg_shoulder_y = (left_shoulder.y + right_shoulder.y) / 2.0
    avg_hip_y = (left_hip.y + right_hip.y) / 2.0
    
    # 1. Is Head Down?
    # Normal posture: nose is much higher than shoulder. Y is smaller.
    # Tilted down: nose drops closer to shoulder level.
    head_down = nose.y > (avg_shoulder_y - 0.20)
    
    # 2. Are Hands Raised?
    # We check if at least one wrist is significantly higher than the hip (i.e. Y is smaller)
    # If hips aren't visible, fallback to checking against shoulders.
    # A wrist Y smaller than hip Y - 0.1 means it's raised.
    # Or, if wrist Y is smaller than shoulder Y + 0.3 means it's held high.
    
    # We use visibility to decide which baseline to use
    hip_visible = left_hip.visibility > 0.5 and right_hip.visibility > 0.5
    
    hand_raised = False
    if hip_visible:
        hand_raised = (left_wrist.y < avg_hip_y - 0.1) or (right_wrist.y < avg_hip_y - 0.1)
    else:
        hand_raised = (left_wrist.y < avg_shoulder_y + 0.3) or (right_wrist.y < avg_shoulder_y + 0.3)

    return head_down and hand_raised

def main():
    parser = argparse.ArgumentParser(description="Focus Lock MVP Desktop")
    parser.add_argument("--video", type=str, default=DEFAULT_VIDEO_PATH, help=f"Absolute path to the video file or folder of videos to play on distraction. (default: {DEFAULT_VIDEO_PATH})")
    parser.add_argument("--camera", type=int, default=0, help="Camera index (default 0)")
    parser.add_argument("--debounce", type=float, default=DEFAULT_DEBOUNCE_SEC, help=f"Seconds of distraction required to trigger the video (default {DEFAULT_DEBOUNCE_SEC})")
    parser.add_argument("--restore-debounce", type=float, default=DEFAULT_RESTORE_DEBOUNCE_SEC, help=f"Seconds of focus required to quit the video (default {DEFAULT_RESTORE_DEBOUNCE_SEC})")
    args = parser.parse_args()

    # Validate video path and build playlist
    playlist = []
    if os.path.isfile(args.video):
        playlist.append(args.video)
    elif os.path.isdir(args.video):
        for ext in ('*.mp4', '*.mov', '*.webm', '*.avi'):
            playlist.extend(glob.glob(os.path.join(args.video, ext)))
            playlist.extend(glob.glob(os.path.join(args.video, ext.upper())))
    
    if not playlist:
        print(f"Error: No video files found at '{args.video}'")
        sys.exit(1)
        
    playlist.sort()
    current_video_idx = 0
    should_loop = len(playlist) == 1

    # Initialize MediaPipe Pose directly via modern Tasks API (Python 3.12 compatible)
    from mediapipe.tasks import python as mp_python
    from mediapipe.tasks.python import vision

    # Create landmarker
    base_options = mp_python.BaseOptions(model_asset_path='pose_landmarker_lite.task')
    options = vision.PoseLandmarkerOptions(
        base_options=base_options,
        output_segmentation_masks=False)
    detector = vision.PoseLandmarker.create_from_options(options)

    cap = cv2.VideoCapture(args.camera)
    if not cap.isOpened():
        print("Error: Could not open camera.")
        sys.exit(1)

    print("--- Focus Lock Started ---")
    print("Press 'q' in the video window to exit.")
    print("Monitoring posture...")

    # State Machine Variables
    is_currently_distracted = False # Immediate frame state
    distraction_start_time = None
    
    focus_restore_start_time = None
    
    player_is_open = False # Track if we've successfully launched the player
    
    empty_frame_count = 0
    last_qt_poll_time = 0.0

    while True:
        success, frame = cap.read()
        if not success:
            empty_frame_count += 1
            if empty_frame_count < 30:
                print(f"Waiting for camera frame ({empty_frame_count}/30)...")
                time.sleep(0.1)
                continue
            else:
                print("\nError: Camera is returning empty frames constantly.")
                print("If you are on macOS: Please ensure 'Terminal' (or your IDE) has 'Camera' permissions.")
                print("Go to System Settings -> Privacy & Security -> Camera -> Enable for your Terminal app.")
                break
        
        # Reset counter on success
        empty_frame_count = 0

        # MediaPipe Tasks expects its own Image format
        image = cv2.cvtColor(frame, cv2.COLOR_BGR2RGB)
        mp_image = mp.Image(image_format=mp.ImageFormat.SRGB, data=image)
        
        results = detector.detect(mp_image)
        
        image = cv2.cvtColor(image, cv2.COLOR_RGB2BGR)

        if results.pose_landmarks:
            # We assume single person, taking the first detected pose structure
            landmarks = results.pose_landmarks[0]
            
            # --- Heuristic Check ---
            is_currently_distracted = is_phone_pose(landmarks)

            # --- State Machine Update ---
            current_time = time.time()
            
            if is_currently_distracted:
                # Reset focus timer
                focus_restore_start_time = None
                
                if distraction_start_time is None:
                    distraction_start_time = current_time
                else:
                    elapsed = current_time - distraction_start_time
                    if elapsed >= args.debounce and not player_is_open:
                        launch_video(playlist[current_video_idx], loop=should_loop)
                        player_is_open = True
                        last_qt_poll_time = current_time
                        
                # If player is open and we have a playlist, poll to see if video finished playing
                if player_is_open and not should_loop:
                    if current_time - last_qt_poll_time > 2.0:
                        last_qt_poll_time = current_time
                        if not is_video_playing():
                            # Video finished, play next one!
                            current_video_idx = (current_video_idx + 1) % len(playlist)
                            launch_video(playlist[current_video_idx], loop=should_loop)

            else:
                # Reset distraction timer
                distraction_start_time = None
                
                if player_is_open:
                    if focus_restore_start_time is None:
                        focus_restore_start_time = current_time
                    else:
                        elapsed = current_time - focus_restore_start_time
                        if elapsed >= args.restore_debounce:
                            quit_video()
                            player_is_open = False
                            focus_restore_start_time = None

        # Flip horizontally for a selfie-view display
        display_frame = cv2.flip(image, 1)

        # Draw Text Overlays ON the flipped frame so it's readable
        status_text = "DISTRACTED" if is_currently_distracted else "FOCUSED"
        color = (0, 0, 255) if is_currently_distracted else (0, 255, 0)
        cv2.putText(display_frame, status_text, (20, 50), cv2.FONT_HERSHEY_SIMPLEX, 1, color, 2, cv2.LINE_AA)
        
        # Add a tiny indicator of state
        state_indicator = "Player: ACTIVE" if player_is_open else "Player: CLOSED"
        cv2.putText(display_frame, state_indicator, (20, 100), cv2.FONT_HERSHEY_SIMPLEX, 0.7, (255, 255, 0), 2)

        # Show the tiny preview window so the user knows it's running
        # Can be resized down easily
        small_frame = cv2.resize(display_frame, (640, 360))
        cv2.imshow('Focus Lock Background Monitor', small_frame)

        if cv2.waitKey(5) & 0xFF == ord('q'):
            break

    # Cleanup
    cap.release()
    cv2.destroyAllWindows()
    if player_is_open:
        quit_video()

if __name__ == "__main__":
    main()
