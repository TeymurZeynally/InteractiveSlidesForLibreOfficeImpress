"""Registers the UNO services, the code is in pythonpath/interactive_slides."""
import unohelper
from interactive_slides.document import commands, embedded
from interactive_slides.show import job

g_ImplementationHelper = unohelper.ImplementationHelper()
for service in (embedded.ObjectFactory, job.DocumentJob, commands.Commands):
    g_ImplementationHelper.addImplementation(service, service.NAME, (service.NAME,))
