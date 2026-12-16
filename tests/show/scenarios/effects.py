# Effects of LibreOffice and two objects on one slide
start()
go(1)
box = objects(1)[0]
over = point(*OVER_AT)
check('before its effect the shape is hidden', not near(shot('before-the-effect').colour(*over), OVER, 12))
key('next', 1.5)
picture = shot('effect')
check('the effect shows the shape over the object', near(picture.colour(*over), OVER, 12), picture.colour(*over))
key('next')
picture = shot('step-under-the-shape')
expect(picture, box, 1, 'then the steps go')
check('the shape stays over the object', near(picture.colour(*over), OVER, 12), picture.colour(*over))
key('prev', 1)
key('prev', 1.5)
picture = shot('effect-taken-back')
expect(picture, box, 0, 'PageUp takes the step back')
check('then PageUp takes the effect back', not near(picture.colour(*over), OVER, 12), picture.colour(*over))

# Two objects: the steps go through the first one, then through the second
go(3)
first, second = objects(3)
for _ in range(3):
    key('next')
picture = shot('first-object-done')
expect(picture, first, 3, 'the first object plays its steps')
expect(picture, second, 0, 'the second one waits')
key('next', 1)
key('next')
picture = shot('second-object')
expect(picture, first, 3, 'the first object keeps its last step')
expect(picture, second, 1, 'then the second object plays')
check('both are on the same slide', slide() == 3, slide())

# A text that appears by click comes before the steps
go(4)
box = objects(4)[0]
key('next', 1.5)
expect(shot('text-appeared'), box, 0, 'the text appears first')
key('next')
expect(shot('step-after-the-text'), box, 1, 'then the steps')
