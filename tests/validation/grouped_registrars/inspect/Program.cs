// Test-only metadata read of actual compiled host entry, not execution.
using System;
using System.Collections.Generic;
using System.IO;
using System.Linq;
using System.Reflection;
using System.Reflection.Emit;
using RyuPy.Runtime;
static class Program {
    static int Len(OperandType t,byte[] b,int i)=>t switch{
        OperandType.InlineNone=>0,OperandType.ShortInlineBrTarget or OperandType.ShortInlineI or OperandType.ShortInlineVar=>1,OperandType.InlineVar=>2,
        OperandType.InlineBrTarget or OperandType.InlineField or OperandType.InlineI or OperandType.InlineMethod or OperandType.InlineSig or OperandType.InlineString or OperandType.InlineTok or OperandType.InlineType or OperandType.ShortInlineR=>4,
        OperandType.InlineI8 or OperandType.InlineR=>8,OperandType.InlineSwitch=>4+4*BitConverter.ToInt32(b,i),_=>throw new Exception("unknown operand")
    };
    static void Main(string[] args){
        _=typeof(PySystem).Assembly;
        var asm=Assembly.LoadFrom(Path.GetFullPath(args.Single()));var entry=asm.EntryPoint!;
        var code=entry.GetMethodBody()!.GetILAsByteArray()!;
        var ops=typeof(OpCodes).GetFields(BindingFlags.Public|BindingFlags.Static).Where(f=>f.FieldType==typeof(OpCode)).Select(f=>(OpCode)f.GetValue(null)!).ToDictionary(o=>o.Value);
        var methods=new List<string>();int prev=-1;
        for(int i=0;i<code.Length;){short n=code[i++];if(n==0xfe)n=unchecked((short)(0xfe00|code[i++]));
            var op=ops[n];int at=i;int len=Len(op.OperandType,code,at);i+=len;
            if(op==OpCodes.Call){var target=entry.Module.ResolveMethod(BitConverter.ToInt32(code,at))!;
                if(target.DeclaringType==typeof(PySystem)){
                    methods.Add(target.Name);
                    if(target.Name=="FinishClosedNativeRegistrationPlan"&&prev!=4093)throw new Exception("exact actual plan mask missing");
                }
            }
            prev=op==OpCodes.Ldc_I4?BitConverter.ToInt32(code,at):-1;
        }
        string[] expected=["InitializeClosedNativeCorePlan","RegisterClosedNativePlanRegexTextWrap","RegisterClosedNativePlanCollections","RegisterClosedNativePlanTypes","RegisterClosedNativePlanFunctools","RegisterClosedNativePlanContextTyping","RegisterClosedNativePlanFuture","RegisterClosedNativePlanDateTime","RegisterClosedNativePlanString","RegisterClosedNativePlanWarnings","RegisterClosedNativePlanOs","FinishClosedNativeRegistrationPlan"];
        if(!methods.SequenceEqual(expected))throw new Exception("actual static call refs: "+string.Join(",",methods));
        Console.WriteLine("ACTUAL_GROUP_HOST_STATIC_METHODREFS "+string.Join(",",methods));
    }
}
