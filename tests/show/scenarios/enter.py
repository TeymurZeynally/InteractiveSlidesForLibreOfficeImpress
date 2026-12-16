# The live page takes the place of the preview without a jump. The pictures differ a little at the edges, but
# a shift by a pixel in any direction must make them differ more
start()
go(1)
key('next', 4)  # the effect of the shape, after it the live page appears
box = objects(1)[0]
live = shot('live')
kill_viewers()
wait(2)
preview = shot('preview')
here = live.changed(preview, box.area)
shifted = {s: live.changed(preview, box.area, shift=s) for s in ((-1, 0), (1, 0), (0, -1), (0, 1))}
check('the live page lies on the preview', here < min(shifted.values()),
      f'{here:.2%} of the pixels differ, moved by a pixel: ' + ', '.join(f'{v:.2%}' for v in shifted.values()))
