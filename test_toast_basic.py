from win10toast import ToastNotifier
import time

toaster = ToastNotifier()
print("Sending toast...")

toaster.show_toast(
    "Test Notification",
    "This is a test toast from Python!",
    duration=10,
    threaded=True
)

# Wait for the toast to show
while toaster.notification_active():
    time.sleep(0.1)
