# The mouse: the slider and the button of the page, a click beside the object
from stages import BACK, slider  # noqa: E402
start()
go(1)
box = objects(1)[0]
# The effect of the shape over the object, then the live HTML takes the place of the picture
key('next', 3.5)
drag(box.at(*slider(0)), box.at(*slider(1.2)))
wait(0.5)
expect(shot('slider-held'), box, 1.2, 'the slider moves the animation')
release()
click(*point(26500, 800), pause=STEP + 0.8)  # an empty place in the corner of the slide
expect(shot('click-beside'), box, 2, 'a click beside the object plays the next step')
click(*box.at(*BACK))
expect(shot('button-back'), box, 1, 'the button of the page works')

end()
start()
go(1)
expect(shot('second-show'), box, 0, 'the second show works')
