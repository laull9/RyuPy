try:
    import writer
except RuntimeError:
    print("failed")
import reader
import writer
fresh=writer.serial
print("function",reader.capture is not fresh,reader.capture(),fresh())
writer.stamp=21
writer.serial=reader.capture
print("restored",writer.serial is reader.capture,writer.serial(),fresh())
