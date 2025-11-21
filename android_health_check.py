import subprocess
import shutil

def run_adb_command(command):
    """Runs an adb command and returns the output."""
    try:
        # command should be a list, e.g., ['adb', 'shell', '...']
        result = subprocess.run(command, capture_output=True, text=True, check=True)
        return result.stdout.strip()
    except subprocess.CalledProcessError as e:
        return None
    except FileNotFoundError:
        return "ADB_NOT_FOUND"

def check_adb_installed():
    """Checks if adb is in the PATH."""
    if shutil.which("adb") is None:
        print("Error: 'adb' is not found in your PATH.")
        print("Please install Android Platform Tools and ensure 'adb' is accessible.")
        return False
    return True

def check_device_connected():
    """Checks if a device is connected via adb."""
    output = run_adb_command(["adb", "devices"])
    if output == "ADB_NOT_FOUND":
        print("Error: adb executable not found.")
        return False

    if output is None:
        print("Error: Failed to run adb devices command.")
        return False

    lines = output.split('\n')
    # First line is "List of devices attached". Subsequent lines are devices.
    devices = [line for line in lines[1:] if line.strip() and "\tdevice" in line]

    if not devices:
        print("No device connected or unauthorized.")
        print("Please connect your Pixel 8 Pro and ensure USB debugging is enabled.")
        return False

    if len(devices) > 1:
        print(f"Warning: Multiple devices found. Using the first one: {devices[0].split()[0]}")

    return True

def get_device_info():
    """Retrieves basic device information."""
    model = run_adb_command(["adb", "shell", "getprop", "ro.product.model"])
    android_version = run_adb_command(["adb", "shell", "getprop", "ro.build.version.release"])
    manufacturer = run_adb_command(["adb", "shell", "getprop", "ro.product.manufacturer"])

    return {
        "Model": model,
        "Manufacturer": manufacturer,
        "Android Version": android_version
    }

def get_uptime():
    """Retrieves device uptime."""
    # Try 'uptime' command first (available on most modern Androids via toybox)
    output = run_adb_command(["adb", "shell", "uptime"])
    if output:
        # Output example: " 10:00:00 up 1 day,  1:00,  0 users,  load average: 0.00, 0.00, 0.00"
        # We just want the "up ..." part usually, but the whole string is informative.
        # Let's clean it up a bit.
        return output.strip()

    # Fallback to /proc/uptime
    output = run_adb_command(["adb", "shell", "cat", "/proc/uptime"])
    if output:
        try:
            seconds = float(output.split()[0])
            hours = int(seconds // 3600)
            minutes = int((seconds % 3600) // 60)
            return f"{hours} hours, {minutes} minutes"
        except (ValueError, IndexError):
            pass

    return "Unknown"

def get_display_info():
    """Retrieves display resolution and density."""
    size = run_adb_command(["adb", "shell", "wm", "size"])
    density = run_adb_command(["adb", "shell", "wm", "density"])

    info = {}
    if size:
        # Output: Physical size: 1440x3120
        info["Resolution"] = size.split(":")[-1].strip()
    else:
        info["Resolution"] = "Unknown"

    if density:
        # Output: Physical density: 560
        info["Density"] = density.split(":")[-1].strip()
    else:
        info["Density"] = "Unknown"

    return info

def get_battery_status():
    """Retrieves battery status."""
    output = run_adb_command(["adb", "shell", "dumpsys", "battery"])
    if not output:
        return {"Error": "Could not retrieve battery info"}

    info = {}
    for line in output.split('\n'):
        line = line.strip()
        if ": " in line:
            key, value = line.split(": ", 1)
            info[key] = value

    # Try to get cycle count from sysfs (common on Pixels)
    cycle_count = run_adb_command(["adb", "shell", "cat", "/sys/class/power_supply/battery/cycle_count"])
    if cycle_count and cycle_count.strip().isdigit():
        info["cycle_count"] = cycle_count.strip()

    # Map constants if possible (simplified)
    status_map = {"1": "Unknown", "2": "Charging", "3": "Discharging", "4": "Not charging", "5": "Full"}
    health_map = {"1": "Unknown", "2": "Good", "3": "Overheat", "4": "Dead", "5": "Over voltage", "6": "Unspecified failure", "7": "Cold"}

    battery_data = {
        "Level": info.get("level", "Unknown") + "%",
        "Status": status_map.get(info.get("status"), info.get("status", "Unknown")),
        "Health": health_map.get(info.get("health"), info.get("health", "Unknown")),
        "Temperature": str(int(info.get("temperature", 0)) / 10) + "°C", # Temp is usually in tenths of a degree
        "Technology": info.get("technology", "Unknown")
    }

    if "cycle_count" in info:
        battery_data["Cycle Count"] = info["cycle_count"]

    return battery_data

def get_storage_info():
    """Retrieves internal storage usage."""
    # using df -h /data usually gives the user data partition
    output = run_adb_command(["adb", "shell", "df", "-h", "/data"])
    if not output:
        return {"Error": "Could not retrieve storage info"}

    lines = output.split('\n')
    if len(lines) < 2:
        return {"Error": "Unexpected df output"}

    # Filesystem      Size  Used Avail Use% Mounted on
    # /dev/block/dm-4 100G   20G   80G  20% /data

    # Sometimes df output wraps lines or might be slightly different
    # Try to find the line that ends with /data
    data_line = None
    for line in lines:
        parts = line.split()
        if parts and parts[-1] == "/data":
             # If the line has stats (Size Used Avail Use%)
             if len(parts) >= 5:
                 data_line = parts
                 break

    if data_line:
        # Format: Filesystem Size Used Avail Use% Mounted on
        # If split: Filesystem (newline) Size ...
        # We found the line ending in /data, so we assume it has the stats.
        # Standard df -h:
        # Filesystem      Size  Used Avail Use% Mounted on
        # /dev/block...   118G   15G  103G  13% /data

        # parts indices depend on if Filesystem is merged or not.
        # But if we split the line ending in /data, it usually has 6 elements if Filesystem is included,
        # or 5 elements if Filesystem was on previous line.
        # Let's count from the end.
        # -1: Mounted on (/data)
        # -2: Use%
        # -3: Avail
        # -4: Used
        # -5: Size

        if len(data_line) >= 5:
            return {
                "Total": data_line[-5],
                "Used": data_line[-4],
                "Free": data_line[-3],
                "Percentage Used": data_line[-2]
            }

    # Fallback to previous naive parsing if specific /data line lookup failed (unlikely)
    parts = lines[1].split()
    if len(parts) >= 5:
        return {
            "Total": parts[1],
            "Used": parts[2],
            "Free": parts[3],
            "Percentage Used": parts[4]
        }
    return {"Error": "Could not parse storage info"}

def get_memory_info():
    """Retrieves memory (RAM) information."""
    # /proc/meminfo is easier to parse than dumpsys meminfo for summary
    output = run_adb_command(["adb", "shell", "cat", "/proc/meminfo"])
    if not output:
        return {"Error": "Could not retrieve memory info"}

    mem_info = {}
    for line in output.split('\n'):
        if "MemTotal:" in line:
            mem_info["Total"] = line.split()[1] # in kB
        if "MemAvailable:" in line:
            mem_info["Available"] = line.split()[1] # in kB

    if "Total" in mem_info and "Available" in mem_info:
        total_gb = int(mem_info["Total"]) / 1024 / 1024
        avail_gb = int(mem_info["Available"]) / 1024 / 1024
        used_gb = total_gb - avail_gb

        return {
            "Total": f"{total_gb:.2f} GB",
            "Used": f"{used_gb:.2f} GB",
            "Available": f"{avail_gb:.2f} GB",
            "Usage": f"{(used_gb/total_gb)*100:.1f}%"
        }

    return {"Error": "Could not parse memory info"}

def print_section(title, data):
    print(f"\n--- {title} ---")
    if isinstance(data, dict):
        for key, value in data.items():
            print(f"{key}: {value}")
    else:
        print(data)

def main():
    print("Checking Android Device Status...\n")

    if not check_adb_installed():
        return

    if not check_device_connected():
        return

    print("Device connected. Gathering information...")

    device_info = get_device_info()
    device_info["Uptime"] = get_uptime() # Add uptime to device info
    print_section("Device Information", device_info)

    display_info = get_display_info()
    print_section("Display Information", display_info)

    battery_info = get_battery_status()
    print_section("Battery Status", battery_info)

    storage_info = get_storage_info()
    print_section("Internal Storage (/data)", storage_info)

    memory_info = get_memory_info()
    print_section("Memory (RAM) Usage", memory_info)

    print("\nCheck complete.")

if __name__ == "__main__":
    main()
