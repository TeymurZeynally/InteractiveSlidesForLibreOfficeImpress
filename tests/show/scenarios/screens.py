# Two screens with the presenter console: the steps are shown on the screen of the show
if system.SCREENS < 2:
    say('one screen, nothing to check')
else:
    start()
    go(1)
    key('next', 1.5)
    key('next')
    picture = shot('two-screens')
    check('the step is on the screen', picture.count(COLOURS[1]) > 3000, picture.count(COLOURS[1]))
    key('escape', 2)
    check('after the show nothing is left on the screens', shot('after').count(COLOURS[1]) < 500)
