# A page that hangs must not take the keys for ever: the preview comes back and the slides turn
start()
go(6)
box = objects(6)[0]
key('next', 3)
check('the show waits for the page', slide() == 6, slide())
wait(4)
check('the live page is gone', not system.viewers(profile))
check('the preview is in its place', near(shot('preview').colour(*box.at(400, 220)), STILL, 12))
key('next', 2)
check('the keys turn the slides again', slide() == 7, slide())
