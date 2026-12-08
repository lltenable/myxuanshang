import bounty, runlog
runlog.install()
d = bounty.Device(4)
for i in range(3):
    f = d.screen()
    print('frame', i + 1, 'ok', f.rgb.shape)
print('tmp png count:', len(list(d.folder.glob('*.png'))))
