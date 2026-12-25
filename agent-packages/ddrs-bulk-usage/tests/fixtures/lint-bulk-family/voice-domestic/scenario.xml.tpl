<?xml version="1.0" encoding="ISO-8859-1" ?>
<scenario>
<traffic>
  <send>
    <command name="CCR">
      <avp name="CC-Request-Type" value="1"></avp>
      <avp name="CC-Time" value="@@CC_TIME@@"></avp>
      <avp name="User-Name" value="@@USER_NAME@@"></avp>
      <avp name="Subscription-Id-Data" value="@@MSISDN@@"></avp>
    </command>
  </send>
</traffic>
</scenario>